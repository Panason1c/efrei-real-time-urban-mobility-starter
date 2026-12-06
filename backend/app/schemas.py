"""Schémas de réponse (documentés automatiquement dans /docs)."""
from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel


class Vehicle(BaseModel):
    bike_id: str
    vehicle_type_id: str
    lat: float
    lon: float
    battery_pct: float | None
    range_km: float | None
    is_disabled: bool
    is_reserved: bool
    is_available: bool
    status: str
    battery_level: str
    last_reported: datetime | None
    snapshot_ts: datetime


class VehiclePage(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[Vehicle]


class VehicleSnapshot(BaseModel):
    snapshot_ts: datetime
    lat: float | None
    lon: float | None
    battery_pct: float | None
    range_km: float | None
    status: str | None
    battery_level: str | None


class Kpis(BaseModel):
    total: int
    available: int
    available_pct: float | None
    disabled: int
    reserved: int
    critical: int
    low: int
    avg_battery_pct: float | None
    avg_range_km: float | None
    snapshot_ts: datetime | None


class Bucket(BaseModel):
    label: str
    min: float
    max: float
    count: int


class CategoryCount(BaseModel):
    key: str
    count: int


class KpiPoint(BaseModel):
    snapshot_ts: datetime
    total: int
    available: int
    disabled: int
    reserved: int
    critical: int
    low: int
    avg_battery_pct: float | None
    avg_range_km: float | None
    temperature_c: float | None
    precipitation_mm: float | None


class IngestionInfo(BaseModel):
    last_run_at: datetime | None
    last_run_status: str | None
    last_success_at: datetime | None
    vehicles_kept: int | None
    age_seconds: float | None
    error: str | None


class Weather(BaseModel):
    observed_at: datetime
    temperature_c: float | None
    humidity_pct: float | None
    precipitation_mm: float | None
    wind_speed_kmh: float | None


class VehicleType(BaseModel):
    vehicle_type_id: str
    form_factor: str | None
    propulsion_type: str | None
    max_range_km: float | None


class Health(BaseModel):
    status: str
    postgres: str
    cassandra: str
