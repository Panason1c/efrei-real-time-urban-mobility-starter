"""Extraction : réutilise les clients du starter kit (starter/api) en ajoutant
des tentatives multiples avec backoff exponentiel en cas d'erreur réseau.

Code réutilisé : starter/api/dott_api.py et starter/api/weather_api.py (starter EFREI).
"""
from __future__ import annotations

import logging
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from starter.api import dott_api, weather_api

logger = logging.getLogger(__name__)


class ExtractionError(RuntimeError):
    """Une source est restée indisponible après toutes les tentatives."""


@dataclass
class RawDottData:
    vehicles: list[dict[str, Any]]
    vehicle_types: list[dict[str, Any]]
    source_updated_at: datetime | None


def with_retries[T](
    func: Callable[[], T],
    *,
    retries: int,
    backoff_seconds: float,
    retry_on: tuple[type[Exception], ...],
    sleep: Callable[[float], None] = time.sleep,
) -> T:
    """Exécute `func` jusqu'à `retries` fois (backoff : b, 2b, 4b...)."""
    attempts = max(1, retries)
    for attempt in range(1, attempts + 1):
        try:
            return func()
        except retry_on as exc:
            if attempt == attempts:
                raise ExtractionError(f"Échec après {attempts} tentative(s) : {exc}") from exc
            delay = backoff_seconds * (2 ** (attempt - 1))
            logger.warning("Tentative %s/%s échouée (%s), nouvel essai dans %.1fs",
                           attempt, attempts, exc, delay)
            sleep(delay)
    raise AssertionError("unreachable")  # pragma: no cover


def _parse_unix(value: Any) -> datetime | None:
    if isinstance(value, (int, float)) and value > 0:
        return datetime.fromtimestamp(value, tz=UTC)
    return None


def fetch_dott(retries: int = 3, backoff_seconds: float = 2.0) -> RawDottData:
    """Récupère les véhicules libres et le référentiel des types de véhicules."""

    def _fetch() -> RawDottData:
        status = dott_api.get_feed("free_bike_status")
        bikes = status.get("data", {}).get("bikes")
        if not isinstance(bikes, list):
            raise dott_api.GBFSError("Le champ data.bikes est absent ou invalide.")
        try:
            types_payload = dott_api.get_feed("vehicle_types")
            types = types_payload.get("data", {}).get("vehicle_types", [])
        except dott_api.GBFSError as exc:
            # Le référentiel est optionnel : on continue sans lui.
            logger.warning("Référentiel vehicle_types indisponible : %s", exc)
            types = []
        return RawDottData(
            vehicles=bikes,
            vehicle_types=types if isinstance(types, list) else [],
            source_updated_at=_parse_unix(status.get("last_updated")),
        )

    return with_retries(_fetch, retries=retries, backoff_seconds=backoff_seconds,
                        retry_on=(dott_api.GBFSError,))


def fetch_weather(
    latitude: float, longitude: float, retries: int = 3, backoff_seconds: float = 2.0
) -> dict[str, Any]:
    """Récupère la météo actuelle (payload Open-Meteo complet)."""
    return with_retries(
        lambda: weather_api.get_current_weather(latitude=latitude, longitude=longitude),
        retries=retries,
        backoff_seconds=backoff_seconds,
        retry_on=(weather_api.WeatherAPIError,),
    )
