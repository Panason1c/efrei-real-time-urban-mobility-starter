"""Chargement PostgreSQL : état courant (upsert + purge), météo, KPI et journal des collectes."""
from __future__ import annotations

import json
from collections.abc import Callable
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from data_pipeline.transform import VEHICLE_COLUMNS, WeatherObservation

SCHEMA_FILE = Path(__file__).parent / "sql" / "postgres_schema.sql"

UPSERT_VEHICLE = f"""
INSERT INTO vehicles_current ({", ".join(VEHICLE_COLUMNS)})
VALUES ({", ".join(["%s"] * len(VEHICLE_COLUMNS))})
ON CONFLICT (bike_id) DO UPDATE SET
{", ".join(f"{c} = EXCLUDED.{c}" for c in VEHICLE_COLUMNS if c != "bike_id")}
"""

UPSERT_TYPE = """
INSERT INTO vehicle_types (vehicle_type_id, form_factor, propulsion_type, max_range_km)
VALUES (%s, %s, %s, %s)
ON CONFLICT (vehicle_type_id) DO UPDATE SET
form_factor = EXCLUDED.form_factor, propulsion_type = EXCLUDED.propulsion_type,
max_range_km = EXCLUDED.max_range_km
"""

UPSERT_WEATHER = """
INSERT INTO weather_observations (observed_at, temperature_c, humidity_pct, precipitation_mm, wind_speed_kmh)
VALUES (%(observed_at)s, %(temperature_c)s, %(humidity_pct)s, %(precipitation_mm)s, %(wind_speed_kmh)s)
ON CONFLICT (observed_at) DO UPDATE SET
temperature_c = EXCLUDED.temperature_c, humidity_pct = EXCLUDED.humidity_pct,
precipitation_mm = EXCLUDED.precipitation_mm, wind_speed_kmh = EXCLUDED.wind_speed_kmh,
ingested_at = now()
"""

INSERT_KPI = """
INSERT INTO kpi_history (snapshot_ts, total, available, disabled, reserved, critical, low,
                         avg_battery_pct, avg_range_km, temperature_c, precipitation_mm)
VALUES (%(snapshot_ts)s, %(total)s, %(available)s, %(disabled)s, %(reserved)s, %(critical)s,
        %(low)s, %(avg_battery_pct)s, %(avg_range_km)s, %(temperature_c)s, %(precipitation_mm)s)
ON CONFLICT (snapshot_ts) DO NOTHING
"""


def _clean(value: Any) -> Any:
    """Convertit les types Pandas/NumPy en types Python acceptés par le driver."""
    if value is None or value is pd.NA or value is pd.NaT:
        return None
    if isinstance(value, float) and pd.isna(value):
        return None
    if isinstance(value, pd.Timestamp):
        return value.to_pydatetime()
    if hasattr(value, "item"):  # numpy scalar
        return value.item()
    return value


def dataframe_rows(df: pd.DataFrame, columns: list[str]) -> list[tuple[Any, ...]]:
    return [tuple(_clean(v) for v in row) for row in df[columns].itertuples(index=False, name=None)]


class PostgresLoader:
    def __init__(self, connect: Callable[[], Any]):
        """`connect` renvoie une connexion psycopg (injectée pour les tests)."""
        self._connect = connect

    @classmethod
    def from_conninfo(cls, conninfo: str) -> PostgresLoader:
        import psycopg

        return cls(lambda: psycopg.connect(conninfo, connect_timeout=10))

    def ensure_schema(self) -> None:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(SCHEMA_FILE.read_text(encoding="utf-8"))

    def start_run(self, started_at: datetime) -> int:
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                "INSERT INTO ingestion_runs (started_at, status) VALUES (%s, 'running') RETURNING id",
                (started_at,),
            )
            return int(cur.fetchone()[0])

    def finish_run(self, run_id: int, finished_at: datetime, status: str,
                   report: dict[str, Any] | None, error: str | None) -> None:
        report = report or {}
        with self._connect() as conn, conn.cursor() as cur:
            cur.execute(
                """UPDATE ingestion_runs SET finished_at = %s, status = %s, vehicles_raw = %s,
                   vehicles_kept = %s, quality_report = %s, error = %s WHERE id = %s""",
                (finished_at, status, report.get("raw_count"), report.get("kept_count"),
                 json.dumps(report), error, run_id),
            )

    def load_snapshot(self, *, vehicles: pd.DataFrame, vehicle_types: pd.DataFrame,
                      weather: WeatherObservation | None, kpis: dict[str, Any],
                      snapshot_ts: datetime) -> None:
        """Charge un snapshot complet dans une seule transaction (tout ou rien)."""
        with self._connect() as conn, conn.transaction(), conn.cursor() as cur:
            if not vehicle_types.empty:
                cur.executemany(UPSERT_TYPE, dataframe_rows(vehicle_types, list(vehicle_types.columns)))
            if not vehicles.empty:
                cur.executemany(UPSERT_VEHICLE, dataframe_rows(vehicles, VEHICLE_COLUMNS))
            cur.execute("DELETE FROM vehicles_current WHERE snapshot_ts < %s", (snapshot_ts,))
            if weather is not None:
                cur.execute(UPSERT_WEATHER, asdict(weather))
            cur.execute(INSERT_KPI, {
                **kpis,
                "snapshot_ts": snapshot_ts,
                "temperature_c": weather.temperature_c if weather else None,
                "precipitation_mm": weather.precipitation_mm if weather else None,
            })
