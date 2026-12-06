"""Filtres communs aux endpoints véhicules / KPI / statistiques.

La clause WHERE est construite uniquement à partir de noms de colonnes fixes ;
les valeurs passent toujours en paramètres liés (pas d'injection SQL possible).
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Annotated, Any, Literal

from fastapi import HTTPException, Query

BatteryLevel = Literal["critical", "low", "ok", "unknown"]
Status = Literal["available", "reserved", "disabled"]


@dataclass(frozen=True)
class VehicleFilters:
    battery_min: float | None = None
    battery_max: float | None = None
    range_min: float | None = None
    range_max: float | None = None
    available: bool | None = None
    status: str | None = None
    battery_level: str | None = None
    vehicle_type: str | None = None

    def where(self, *extra: str) -> tuple[str, list[Any]]:
        conditions: list[tuple[str, Any]] = [
            ("battery_pct >= %s", self.battery_min),
            ("battery_pct < %s", self.battery_max),
            ("range_km >= %s", self.range_min),
            ("range_km <= %s", self.range_max),
            ("is_available = %s", self.available),
            ("status = %s", self.status),
            ("battery_level = %s", self.battery_level),
            ("vehicle_type_id = %s", self.vehicle_type),
        ]
        clauses = [sql for sql, value in conditions if value is not None]
        args = [value for _, value in conditions if value is not None]
        clauses.extend(extra)
        return ("WHERE " + " AND ".join(clauses)) if clauses else "", args


def vehicle_filters(
    battery_min: Annotated[float | None, Query(ge=0, le=100, description="Batterie minimale (%)")] = None,
    battery_max: Annotated[float | None, Query(
        ge=0, le=100, description="Batterie maximale exclue (%), ex. 20 = véhicules critiques")] = None,
    range_min: Annotated[float | None, Query(ge=0, description="Autonomie minimale (km)")] = None,
    range_max: Annotated[float | None, Query(ge=0, description="Autonomie maximale (km)")] = None,
    available: Annotated[bool | None, Query(description="Disponibilité estimée")] = None,
    status: Annotated[Status | None, Query()] = None,
    battery_level: Annotated[BatteryLevel | None, Query()] = None,
    vehicle_type: Annotated[str | None, Query(max_length=100)] = None,
) -> VehicleFilters:
    if battery_min is not None and battery_max is not None and battery_min > battery_max:
        raise HTTPException(status_code=422, detail="battery_min doit être <= battery_max")
    if range_min is not None and range_max is not None and range_min > range_max:
        raise HTTPException(status_code=422, detail="range_min doit être <= range_max")
    return VehicleFilters(battery_min, battery_max, range_min, range_max, available,
                          status, battery_level, vehicle_type)
