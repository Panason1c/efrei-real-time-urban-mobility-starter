"""Chargement Cassandra : historisation des snapshots (écritures concurrentes)."""
from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import datetime
from pathlib import Path
from typing import Any

import pandas as pd

from data_pipeline.config import CassandraSettings
from data_pipeline.load_postgres import dataframe_rows

logger = logging.getLogger(__name__)

SCHEMA_FILE = Path(__file__).parent / "sql" / "cassandra_schema.cql"

SNAPSHOT_COLUMNS = [
    "bike_id", "snapshot_ts", "vehicle_type_id", "lat", "lon", "battery_pct", "range_km",
    "is_disabled", "is_reserved", "status", "battery_level", "last_reported",
]


def render_schema(keyspace: str, replication: str, ttl_seconds: int) -> list[str]:
    """Lit le fichier CQL, remplace les variables et renvoie les instructions une à une."""
    lines = [
        line for line in SCHEMA_FILE.read_text(encoding="utf-8").splitlines()
        if not line.strip().startswith("--")
    ]
    text = ("\n".join(lines)
            .replace("{keyspace}", keyspace)
            .replace("{replication}", replication)
            .replace("{ttl}", str(ttl_seconds)))
    return [stmt.strip() for stmt in text.split(";") if stmt.strip()]


def snapshot_hour(ts: datetime) -> datetime:
    return ts.replace(minute=0, second=0, microsecond=0)


class CassandraLoader:
    def __init__(self, session: Any, settings: CassandraSettings,
                 execute_concurrent: Callable[..., Any] | None = None):
        self._session = session
        self._settings = settings
        self._execute_concurrent = execute_concurrent

    @classmethod
    def connect(cls, settings: CassandraSettings) -> CassandraLoader:
        from cassandra.auth import PlainTextAuthProvider
        from cassandra.cluster import Cluster
        from cassandra.concurrent import execute_concurrent_with_args
        from cassandra.policies import DCAwareRoundRobinPolicy, TokenAwarePolicy

        auth = (PlainTextAuthProvider(settings.username, settings.password)
                if settings.username else None)
        cluster = Cluster(
            list(settings.hosts), port=settings.port, auth_provider=auth, connect_timeout=15,
            protocol_version=5,
            load_balancing_policy=TokenAwarePolicy(DCAwareRoundRobinPolicy(local_dc=settings.local_dc)),
        )
        return cls(cluster.connect(), settings, execute_concurrent_with_args)

    def ensure_schema(self) -> None:
        s = self._settings
        for statement in render_schema(s.keyspace, s.replication, s.ttl_seconds):
            self._session.execute(statement)

    def _prepare(self, table: str, columns: list[str]) -> Any:
        from cassandra import ConsistencyLevel

        stmt = self._session.prepare(
            f"INSERT INTO {self._settings.keyspace}.{table} ({', '.join(columns)}) "
            f"VALUES ({', '.join(['?'] * len(columns))})"
        )
        stmt.consistency_level = getattr(ConsistencyLevel, self._settings.write_consistency)
        return stmt

    def load_snapshot(self, vehicles: pd.DataFrame, snapshot_ts: datetime) -> int:
        if vehicles.empty:
            return 0
        rows = dataframe_rows(vehicles, SNAPSHOT_COLUMNS)
        hour = snapshot_hour(snapshot_ts)
        by_vehicle = self._prepare("vehicle_snapshots_by_vehicle", SNAPSHOT_COLUMNS)
        by_hour = self._prepare("vehicle_snapshots_by_hour", ["snapshot_hour", *SNAPSHOT_COLUMNS])
        failures = 0
        for stmt, params in ((by_vehicle, rows), (by_hour, [(hour, *r) for r in rows])):
            results = self._execute_concurrent(self._session, stmt, params,
                                               concurrency=64, raise_on_first_error=False)
            failures += sum(1 for ok, _ in results if not ok)
        if failures:
            raise RuntimeError(f"{failures} écriture(s) Cassandra en échec")
        logger.info("Cassandra : %s véhicules historisés (2 tables)", len(rows))
        return len(rows)

    def close(self) -> None:
        cluster = getattr(self._session, "cluster", None)
        if cluster is not None:
            cluster.shutdown()
