"""API REST Urban Mobility (FastAPI).

Lancement local : uvicorn backend.app.main:app --reload
Documentation interactive : /docs (Swagger) et /redoc.
"""
from __future__ import annotations

import logging
import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from datetime import datetime
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from prometheus_client import Gauge
from prometheus_fastapi_instrumentator import Instrumentator

from backend.app import schemas
from backend.app.filters import VehicleFilters, vehicle_filters
from backend.app.repository import CassandraUnavailable, Repository

logger = logging.getLogger(__name__)

INGESTION_AGE = Gauge("mobility_last_ingestion_age_seconds",
                      "Secondes écoulées depuis la dernière collecte réussie")
VEHICLES_TOTAL = Gauge("mobility_vehicles_total", "Véhicules dans le dernier snapshot")
VEHICLES_CRITICAL = Gauge("mobility_vehicles_critical", "Véhicules avec batterie < 20 %")
POSTGRES_UP = Gauge("mobility_postgres_up", "1 si PostgreSQL répond")
CASSANDRA_UP = Gauge("mobility_cassandra_up", "1 si Cassandra répond")

Filters = Annotated[VehicleFilters, Depends(vehicle_filters)]


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:  # pragma: no cover - I/O réel
    from backend.app.db import create_cassandra_session, create_pool
    from data_pipeline.config import Settings

    settings = Settings.from_env()
    read_cl = os.environ.get("CASSANDRA_READ_CONSISTENCY", "LOCAL_QUORUM")
    factory = ((lambda: create_cassandra_session(settings.cassandra, read_cl))
               if settings.cassandra_enabled else None)
    repository = Repository(create_pool(settings.postgres), keyspace=settings.cassandra.keyspace,
                            cassandra_factory=factory)
    repository.cassandra_session()  # première tentative ; nouvel essai toutes les 30 s si échec
    app.state.repository = repository
    try:
        yield
    finally:  # fermeture garantie même en cas d'arrêt anormal
        repository.close()


def get_repository(request: Request) -> Repository:
    return request.app.state.repository


Repo = Annotated[Repository, Depends(get_repository)]

app = FastAPI(
    title="Urban Mobility Intelligence API",
    description="Flotte Dott Paris (GBFS) enrichie de la météo Open-Meteo. "
                "« Disponible » = non désactivé et non réservé (estimation, pas une garantie commerciale).",
    version=os.environ.get("APP_VERSION", "dev"),
    lifespan=lifespan,
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[o.strip() for o in os.environ.get("CORS_ORIGINS", "*").split(",") if o.strip()],
    allow_methods=["GET"],
    allow_headers=["*"],
)


@app.exception_handler(Exception)
async def database_error_handler(request: Request, exc: Exception) -> JSONResponse:
    """Toute erreur non prévue (base injoignable...) -> 503 JSON, sans fuite de détails internes."""
    logger.exception("Erreur sur %s", request.url.path)
    return JSONResponse(status_code=503, content={"detail": "Service temporairement indisponible"})


def update_business_metrics(repo: Repository) -> None:
    """Met à jour les jauges Prometheus métier (appelé à chaque scrape de /metrics)."""
    postgres_ok = repo.ping_postgres()
    POSTGRES_UP.set(1 if postgres_ok else 0)
    CASSANDRA_UP.set(1 if repo.ping_cassandra() == "ok" else 0)
    if not postgres_ok:
        return
    info = repo.last_ingestion()
    INGESTION_AGE.set(info["age_seconds"] if info["age_seconds"] is not None else float("nan"))
    kpis = repo.kpis(VehicleFilters())
    VEHICLES_TOTAL.set(kpis["total"])
    VEHICLES_CRITICAL.set(kpis["critical"])


@app.middleware("http")
async def refresh_metrics(request: Request, call_next):
    if request.url.path == "/metrics" and hasattr(request.app.state, "repository"):
        try:
            update_business_metrics(request.app.state.repository)
        except Exception:  # noqa: BLE001 - /metrics doit toujours répondre
            logger.warning("Mise à jour des métriques métier impossible", exc_info=True)
    return await call_next(request)


Instrumentator(excluded_handlers=["/metrics"]).instrument(app).expose(app, include_in_schema=False)


# --- Santé ------------------------------------------------------------------
@app.get("/api/health", response_model=schemas.Health, tags=["santé"],
         responses={503: {"model": schemas.Health}})
def health(repo: Repo) -> JSONResponse:
    postgres = "ok" if repo.ping_postgres() else "down"
    cassandra = repo.ping_cassandra()
    if postgres != "ok":
        status = "down"
    else:
        status = "degraded" if cassandra == "down" else "ok"
    body = {"status": status, "postgres": postgres, "cassandra": cassandra}
    return JSONResponse(status_code=200 if postgres == "ok" else 503, content=body)


# --- Véhicules ----------------------------------------------------------------
@app.get("/api/vehicles", response_model=schemas.VehiclePage, tags=["véhicules"])
def list_vehicles(
    repo: Repo, filters: Filters,
    limit: Annotated[int, Query(ge=1, le=10000)] = 1000,
    offset: Annotated[int, Query(ge=0)] = 0,
) -> dict:
    """Véhicules du dernier snapshot, triés par batterie croissante. Ex. `?battery_max=20` = critiques."""
    total, items = repo.list_vehicles(filters, limit, offset)
    return {"total": total, "limit": limit, "offset": offset, "items": items}


@app.get("/api/vehicles/{bike_id}", response_model=schemas.Vehicle, tags=["véhicules"],
         responses={404: {"description": "Véhicule inconnu"}})
def get_vehicle(bike_id: str, repo: Repo) -> dict:
    vehicle = repo.get_vehicle(bike_id)
    if vehicle is None:
        raise HTTPException(status_code=404, detail=f"Véhicule {bike_id} introuvable")
    return vehicle


@app.get("/api/vehicles/{bike_id}/history", response_model=list[schemas.VehicleSnapshot],
         tags=["véhicules"], responses={503: {"description": "Cassandra indisponible"}})
def vehicle_history(bike_id: str, repo: Repo,
                    limit: Annotated[int, Query(ge=1, le=1000)] = 100) -> list[dict]:
    """Historique d'un véhicule (snapshots Cassandra, du plus récent au plus ancien)."""
    try:
        return repo.vehicle_history(bike_id, limit)
    except CassandraUnavailable as exc:
        raise HTTPException(status_code=503, detail="Historique indisponible (Cassandra)") from exc


@app.get("/api/vehicle-types", response_model=list[schemas.VehicleType], tags=["véhicules"])
def vehicle_types(repo: Repo) -> list[dict]:
    return repo.vehicle_types()


# --- KPI et statistiques -------------------------------------------------------
@app.get("/api/kpis", response_model=schemas.Kpis, tags=["indicateurs"])
def kpis(repo: Repo, filters: Filters) -> dict:
    """Indicateurs du dernier snapshot (les filtres s'appliquent)."""
    return repo.kpis(filters)


@app.get("/api/stats/battery-distribution", response_model=list[schemas.Bucket], tags=["indicateurs"])
def battery_distribution(repo: Repo, filters: Filters) -> list[dict]:
    return repo.battery_distribution(filters)


@app.get("/api/stats/range-distribution", response_model=list[schemas.Bucket], tags=["indicateurs"])
def range_distribution(repo: Repo, filters: Filters) -> list[dict]:
    return repo.range_distribution(filters)


@app.get("/api/stats/status", response_model=list[schemas.CategoryCount], tags=["indicateurs"])
def status_breakdown(repo: Repo, filters: Filters) -> list[dict]:
    return repo.count_by("status", filters)


@app.get("/api/stats/vehicle-types", response_model=list[schemas.CategoryCount], tags=["indicateurs"])
def type_breakdown(repo: Repo, filters: Filters) -> list[dict]:
    return repo.count_by("vehicle_type_id", filters)


@app.get("/api/stats/battery-levels", response_model=list[schemas.CategoryCount], tags=["indicateurs"])
def battery_level_breakdown(repo: Repo, filters: Filters) -> list[dict]:
    return repo.count_by("battery_level", filters)


@app.get("/api/history/kpis", response_model=list[schemas.KpiPoint], tags=["indicateurs"])
def kpi_history(
    repo: Repo,
    start: Annotated[datetime | None,
                     Query(alias="from", description="Début (ISO 8601), défaut : -24 h")] = None,
    end: Annotated[datetime | None,
                   Query(alias="to", description="Fin (ISO 8601), défaut : maintenant")] = None,
    limit: Annotated[int, Query(ge=1, le=5000)] = 500,
) -> list[dict]:
    """Évolution des KPI (une ligne par collecte) sur une période."""
    if start and end and start > end:
        raise HTTPException(status_code=422, detail="'from' doit être antérieur à 'to'")
    return repo.kpi_history(start, end, limit)


# --- Méta -------------------------------------------------------------------------
@app.get("/api/meta/last-ingestion", response_model=schemas.IngestionInfo, tags=["méta"])
def last_ingestion(repo: Repo) -> dict:
    return repo.last_ingestion()


@app.get("/api/weather/current", response_model=schemas.Weather, tags=["méta"],
         responses={404: {"description": "Aucune observation"}})
def current_weather(repo: Repo) -> dict:
    weather = repo.current_weather()
    if weather is None:
        raise HTTPException(status_code=404, detail="Aucune observation météo")
    return weather
