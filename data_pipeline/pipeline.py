"""Orchestration d'une collecte : extract -> transform -> load (PostgreSQL puis Cassandra).

Stratégie d'alimentation :
- PostgreSQL est la source du dashboard (état courant + KPI) : son chargement est bloquant ;
- Cassandra historise les snapshots : un échec est journalisé (statut `partial`)
  sans empêcher la mise à jour de l'état courant.
- Météo indisponible : la collecte continue sans météo (statut `partial`).
"""
from __future__ import annotations

import logging
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from data_pipeline import extract, transform
from data_pipeline.config import Settings

logger = logging.getLogger(__name__)

STATUS_SUCCESS = "success"
STATUS_PARTIAL = "partial"
STATUS_FAILED = "failed"


@dataclass
class RunResult:
    status: str
    snapshot_ts: datetime
    kpis: dict[str, Any] = field(default_factory=dict)
    report: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    error: str | None = None


def run_once(
    settings: Settings,
    postgres: Any,
    cassandra: Any | None,
    *,
    fetch_dott: Callable[..., extract.RawDottData] = extract.fetch_dott,
    fetch_weather: Callable[..., dict[str, Any]] = extract.fetch_weather,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> RunResult:
    snapshot_ts = now()
    run_id = postgres.start_run(snapshot_ts)
    result = RunResult(status=STATUS_SUCCESS, snapshot_ts=snapshot_ts)
    try:
        raw = fetch_dott(retries=settings.http_retries, backoff_seconds=settings.http_backoff_seconds)
        vehicles, report = transform.transform_vehicles(raw.vehicles, snapshot_ts)
        types = transform.transform_vehicle_types(raw.vehicle_types)
        result.report = report.to_dict()

        weather = None
        try:
            payload = fetch_weather(settings.weather_latitude, settings.weather_longitude,
                                    retries=settings.http_retries,
                                    backoff_seconds=settings.http_backoff_seconds)
            weather = transform.transform_weather(payload, snapshot_ts)
        except extract.ExtractionError as exc:
            result.warnings.append(f"Météo indisponible : {exc}")

        result.kpis = transform.compute_kpis(vehicles)
        postgres.load_snapshot(vehicles=vehicles, vehicle_types=types, weather=weather,
                               kpis=result.kpis, snapshot_ts=snapshot_ts)

        if cassandra is not None:
            try:
                cassandra.load_snapshot(vehicles, snapshot_ts)
            except Exception as exc:  # noqa: BLE001 - l'historique ne doit pas bloquer l'état courant
                result.warnings.append(f"Cassandra : {exc}")

        if result.warnings:
            result.status = STATUS_PARTIAL
            result.error = " | ".join(result.warnings)
    except Exception as exc:  # noqa: BLE001 - toute erreur est tracée dans ingestion_runs
        logger.exception("Collecte en échec")
        result.status = STATUS_FAILED
        result.error = str(exc)

    postgres.finish_run(run_id, now(), result.status, result.report, result.error)
    logger.info("Collecte %s : %s | KPI=%s", result.status, snapshot_ts.isoformat(), result.kpis)
    return result
