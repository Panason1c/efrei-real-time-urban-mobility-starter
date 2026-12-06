"""Connexions aux bases (pool PostgreSQL, session Cassandra) créées au démarrage de l'API."""
from __future__ import annotations

import logging
from typing import Any

from data_pipeline.config import CassandraSettings, PostgresSettings

logger = logging.getLogger(__name__)


def create_pool(settings: PostgresSettings) -> Any:  # pragma: no cover - I/O réel
    from psycopg_pool import ConnectionPool

    # open=True : le pool se (re)connecte en arrière-plan ; l'API démarre même si la base est absente.
    return ConnectionPool(settings.conninfo, min_size=1, max_size=10, open=True,
                          kwargs={"connect_timeout": 5})


def create_cassandra_session(settings: CassandraSettings, read_consistency: str) -> Any:  # pragma: no cover
    try:
        from cassandra import ConsistencyLevel
        from cassandra.auth import PlainTextAuthProvider
        from cassandra.cluster import EXEC_PROFILE_DEFAULT, Cluster, ExecutionProfile
        from cassandra.policies import DCAwareRoundRobinPolicy, TokenAwarePolicy

        profile = ExecutionProfile(
            load_balancing_policy=TokenAwarePolicy(DCAwareRoundRobinPolicy(local_dc=settings.local_dc)),
            consistency_level=getattr(ConsistencyLevel, read_consistency),
            request_timeout=5,
        )
        auth = (PlainTextAuthProvider(settings.username, settings.password)
                if settings.username else None)
        cluster = Cluster(list(settings.hosts), port=settings.port, auth_provider=auth,
                          protocol_version=5, connect_timeout=10,
                          execution_profiles={EXEC_PROFILE_DEFAULT: profile})
        return cluster.connect()
    except Exception:  # noqa: BLE001
        logger.exception("Cassandra injoignable : l'historique véhicule sera indisponible")
        return None
