-- PostgreSQL : état courant de la flotte, référentiels, météo, KPI agrégés et journal des collectes.
-- Script idempotent, exécuté par l'ETL au démarrage.

CREATE TABLE IF NOT EXISTS vehicle_types (
    vehicle_type_id TEXT PRIMARY KEY,
    form_factor     TEXT,
    propulsion_type TEXT,
    max_range_km    DOUBLE PRECISION
);

-- Dernier snapshot uniquement : les véhicules absents du flux (loués, retirés) sont supprimés.
CREATE TABLE IF NOT EXISTS vehicles_current (
    bike_id         TEXT PRIMARY KEY,
    vehicle_type_id TEXT NOT NULL,
    lat             DOUBLE PRECISION NOT NULL,
    lon             DOUBLE PRECISION NOT NULL,
    battery_pct     DOUBLE PRECISION,
    range_km        DOUBLE PRECISION,
    is_disabled     BOOLEAN NOT NULL,
    is_reserved     BOOLEAN NOT NULL,
    is_available    BOOLEAN NOT NULL,
    status          TEXT NOT NULL,
    battery_level   TEXT NOT NULL,
    last_reported   TIMESTAMPTZ,
    snapshot_ts     TIMESTAMPTZ NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_vehicles_current_battery ON vehicles_current (battery_pct);
CREATE INDEX IF NOT EXISTS idx_vehicles_current_status ON vehicles_current (status);

CREATE TABLE IF NOT EXISTS weather_observations (
    observed_at      TIMESTAMPTZ PRIMARY KEY,
    temperature_c    DOUBLE PRECISION,
    humidity_pct     DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION,
    wind_speed_kmh   DOUBLE PRECISION,
    ingested_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- Une ligne par collecte : alimente les graphiques d'évolution du dashboard.
CREATE TABLE IF NOT EXISTS kpi_history (
    snapshot_ts      TIMESTAMPTZ PRIMARY KEY,
    total            INTEGER NOT NULL,
    available        INTEGER NOT NULL,
    disabled         INTEGER NOT NULL,
    reserved         INTEGER NOT NULL,
    critical         INTEGER NOT NULL,
    low              INTEGER NOT NULL,
    avg_battery_pct  DOUBLE PRECISION,
    avg_range_km     DOUBLE PRECISION,
    temperature_c    DOUBLE PRECISION,
    precipitation_mm DOUBLE PRECISION
);

CREATE TABLE IF NOT EXISTS ingestion_runs (
    id             BIGSERIAL PRIMARY KEY,
    started_at     TIMESTAMPTZ NOT NULL,
    finished_at    TIMESTAMPTZ,
    status         TEXT NOT NULL,
    vehicles_raw   INTEGER,
    vehicles_kept  INTEGER,
    quality_report JSONB,
    error          TEXT
);
