"""Transformation : nettoyage, validation et normalisation avec Pandas.

Règles appliquées (documentées dans docs/etl.md) :
- lignes sans `bike_id` supprimées ;
- doublons sur `bike_id` : on garde la remontée la plus récente ;
- coordonnées non numériques ou hors de l'emprise Paris / petite couronne supprimées ;
- batterie normalisée en % (0-100), sinon NULL ;
- autonomie convertie en km, valeurs négatives -> NULL ;
- `is_disabled` / `is_reserved` absents -> False ;
- `last_reported` converti en UTC ; date absente, nulle ou dans le futur (> 1 h) -> NULL.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

import pandas as pd

from data_pipeline import rules

# Emprise Paris + petite couronne (zone d'opération Dott Paris).
PARIS_BBOX = {"lat_min": 48.70, "lat_max": 49.05, "lon_min": 2.05, "lon_max": 2.65}

VEHICLE_COLUMNS = [
    "bike_id", "vehicle_type_id", "lat", "lon", "battery_pct", "range_km",
    "is_disabled", "is_reserved", "is_available", "status", "battery_level",
    "last_reported", "snapshot_ts",
]


@dataclass
class QualityReport:
    raw_count: int = 0
    kept_count: int = 0
    missing_id: int = 0
    duplicates: int = 0
    invalid_coordinates: int = 0
    invalid_battery: int = 0
    invalid_range: int = 0
    invalid_last_reported: int = 0
    notes: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _to_bool(series: pd.Series) -> pd.Series:
    """True uniquement pour True / 1 / "true" ; toute autre valeur (absente, invalide) -> False."""
    truthy = {True, "true", "True"}  # 1 == True en Python : couvert par l'ensemble
    return series.map(lambda v: v in truthy).astype(bool)


def transform_vehicles(
    raw: list[dict[str, Any]], snapshot_ts: datetime
) -> tuple[pd.DataFrame, QualityReport]:
    report = QualityReport(raw_count=len(raw))
    df = pd.DataFrame(raw)
    if df.empty:
        report.notes.append("Flux véhicules vide")
        return pd.DataFrame(columns=VEHICLE_COLUMNS), report

    for col in ["bike_id", "vehicle_type_id", "lat", "lon", "current_fuel_percent",
                "current_range_meters", "is_disabled", "is_reserved", "last_reported"]:
        if col not in df.columns:
            df[col] = None

    # Identifiant obligatoire
    df["bike_id"] = df["bike_id"].astype("string").str.strip()
    mask_id = df["bike_id"].notna() & (df["bike_id"] != "")
    report.missing_id = int((~mask_id).sum())
    df = df[mask_id].copy()

    # Date de remontée -> UTC
    reported = pd.to_numeric(df["last_reported"], errors="coerce")
    reported = reported.where(reported > 0)
    df["last_reported"] = pd.to_datetime(reported, unit="s", utc=True)
    future_limit = pd.Timestamp(snapshot_ts) + timedelta(hours=1)
    df.loc[df["last_reported"] > future_limit, "last_reported"] = pd.NaT
    report.invalid_last_reported = int(df["last_reported"].isna().sum())

    # Doublons : garder la remontée la plus récente
    before = len(df)
    df = (df.sort_values("last_reported", ascending=False, na_position="last")
            .drop_duplicates(subset="bike_id", keep="first"))
    report.duplicates = before - len(df)

    # Coordonnées
    df["lat"] = pd.to_numeric(df["lat"], errors="coerce")
    df["lon"] = pd.to_numeric(df["lon"], errors="coerce")
    mask_geo = (
        df["lat"].between(PARIS_BBOX["lat_min"], PARIS_BBOX["lat_max"])
        & df["lon"].between(PARIS_BBOX["lon_min"], PARIS_BBOX["lon_max"])
    )
    report.invalid_coordinates = int((~mask_geo).sum())
    df = df[mask_geo].copy()

    # Batterie en %
    df["battery_pct"] = df["current_fuel_percent"].map(rules.normalize_battery).astype("Float64")
    report.invalid_battery = int(df["battery_pct"].isna().sum())

    # Autonomie en km
    range_m = pd.to_numeric(df["current_range_meters"], errors="coerce")
    range_m = range_m.where(range_m >= 0)
    df["range_km"] = (range_m / 1000).round(2).astype("Float64")
    report.invalid_range = int(df["range_km"].isna().sum())

    # États et règles métier
    df["is_disabled"] = _to_bool(df["is_disabled"])
    df["is_reserved"] = _to_bool(df["is_reserved"])
    flags = list(zip(df["is_disabled"], df["is_reserved"], strict=True))
    df["is_available"] = [rules.is_available(d, r) for d, r in flags]
    df["status"] = [rules.vehicle_status(d, r) for d, r in flags]
    df["battery_level"] = [
        rules.battery_level(None if pd.isna(b) else float(b)) for b in df["battery_pct"]
    ]
    df["vehicle_type_id"] = df["vehicle_type_id"].astype("string").fillna("unknown")
    df["snapshot_ts"] = pd.Timestamp(snapshot_ts)

    df = df[VEHICLE_COLUMNS].reset_index(drop=True)
    report.kept_count = len(df)
    return df, report


def transform_vehicle_types(raw: list[dict[str, Any]]) -> pd.DataFrame:
    columns = ["vehicle_type_id", "form_factor", "propulsion_type", "max_range_km"]
    df = pd.DataFrame(raw)
    if df.empty or "vehicle_type_id" not in df.columns:
        return pd.DataFrame(columns=columns)
    for col in ["form_factor", "propulsion_type", "max_range_meters"]:
        if col not in df.columns:
            df[col] = None
    df = df.dropna(subset=["vehicle_type_id"]).drop_duplicates("vehicle_type_id")
    df["max_range_km"] = (pd.to_numeric(df["max_range_meters"], errors="coerce") / 1000).astype("Float64")
    return df[columns].reset_index(drop=True)


@dataclass
class WeatherObservation:
    observed_at: datetime
    temperature_c: float | None
    humidity_pct: float | None
    precipitation_mm: float | None
    wind_speed_kmh: float | None


def _bounded(value: Any, low: float, high: float) -> float | None:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    return number if low <= number <= high else None


def transform_weather(payload: dict[str, Any], fallback_time: datetime) -> WeatherObservation:
    """Convertit le bloc `current` d'Open-Meteo (heure locale) en observation UTC."""
    current = payload.get("current") or {}
    offset = timedelta(seconds=int(payload.get("utc_offset_seconds") or 0))
    try:
        local = datetime.fromisoformat(str(current.get("time")))
        observed_at = (local - offset).replace(tzinfo=UTC)
    except ValueError:
        observed_at = fallback_time
    return WeatherObservation(
        observed_at=observed_at,
        temperature_c=_bounded(current.get("temperature_2m"), -50, 60),
        humidity_pct=_bounded(current.get("relative_humidity_2m"), 0, 100),
        precipitation_mm=_bounded(current.get("precipitation"), 0, 500),
        wind_speed_kmh=_bounded(current.get("wind_speed_10m"), 0, 400),
    )


def compute_kpis(df: pd.DataFrame) -> dict[str, Any]:
    """Indicateurs agrégés d'un snapshot (alimentent kpi_history)."""
    total = len(df)
    if total == 0:
        return {"total": 0, "available": 0, "disabled": 0, "reserved": 0, "critical": 0,
                "low": 0, "avg_battery_pct": None, "avg_range_km": None}
    avg_battery = df["battery_pct"].mean()
    avg_range = df["range_km"].mean()
    return {
        "total": total,
        "available": int(df["is_available"].sum()),
        "disabled": int(df["is_disabled"].sum()),
        "reserved": int(df["is_reserved"].sum()),
        "critical": int((df["battery_level"] == rules.LEVEL_CRITICAL).sum()),
        "low": int((df["battery_level"] == rules.LEVEL_LOW).sum()),
        "avg_battery_pct": None if pd.isna(avg_battery) else round(float(avg_battery), 2),
        "avg_range_km": None if pd.isna(avg_range) else round(float(avg_range), 2),
    }
