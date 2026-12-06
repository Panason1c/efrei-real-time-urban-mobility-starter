"""Configuration du pipeline, lue uniquement depuis les variables d'environnement.

Aucune valeur sensible n'a de valeur par défaut réelle : les mots de passe
doivent être fournis par l'environnement (fichier .env local, Secret Kubernetes).
"""
from __future__ import annotations

import os
from dataclasses import dataclass, field


def _env(name: str, default: str) -> str:
    return os.environ.get(name, default)


def _env_int(name: str, default: int) -> int:
    return int(os.environ.get(name, str(default)))


def _env_float(name: str, default: float) -> float:
    return float(os.environ.get(name, str(default)))


@dataclass(frozen=True)
class PostgresSettings:
    host: str = "localhost"
    port: int = 5432
    database: str = "mobility"
    user: str = "mobility"
    password: str = ""

    @property
    def conninfo(self) -> str:
        return (
            f"host={self.host} port={self.port} dbname={self.database} "
            f"user={self.user} password={self.password}"
        )


@dataclass(frozen=True)
class CassandraSettings:
    hosts: tuple[str, ...] = ("localhost",)
    port: int = 9042
    keyspace: str = "mobility"
    username: str = ""
    password: str = ""
    # Stratégie de réplication utilisée si le keyspace n'existe pas encore.
    # En dev : SimpleStrategy RF=1 ; sur le cluster K8s : NetworkTopologyStrategy RF=3.
    replication: str = "{'class': 'SimpleStrategy', 'replication_factor': 1}"
    write_consistency: str = "LOCAL_QUORUM"
    ttl_seconds: int = 30 * 24 * 3600
    local_dc: str = "datacenter1"


@dataclass(frozen=True)
class Settings:
    postgres: PostgresSettings = field(default_factory=PostgresSettings)
    cassandra: CassandraSettings = field(default_factory=CassandraSettings)
    cassandra_enabled: bool = True
    weather_latitude: float = 48.8566
    weather_longitude: float = 2.3522
    http_retries: int = 3
    http_backoff_seconds: float = 2.0
    interval_seconds: int = 300

    @classmethod
    def from_env(cls) -> Settings:
        postgres = PostgresSettings(
            host=_env("POSTGRES_HOST", "localhost"),
            port=_env_int("POSTGRES_PORT", 5432),
            database=_env("POSTGRES_DB", "mobility"),
            user=_env("POSTGRES_USER", "mobility"),
            password=_env("POSTGRES_PASSWORD", ""),
        )
        cassandra = CassandraSettings(
            hosts=tuple(
                h.strip() for h in _env("CASSANDRA_HOSTS", "localhost").split(",") if h.strip()
            ),
            port=_env_int("CASSANDRA_PORT", 9042),
            keyspace=_env("CASSANDRA_KEYSPACE", "mobility"),
            username=_env("CASSANDRA_USERNAME", ""),
            password=_env("CASSANDRA_PASSWORD", ""),
            replication=_env(
                "CASSANDRA_REPLICATION",
                "{'class': 'SimpleStrategy', 'replication_factor': 1}",
            ),
            write_consistency=_env("CASSANDRA_WRITE_CONSISTENCY", "LOCAL_QUORUM"),
            ttl_seconds=_env_int("CASSANDRA_TTL_SECONDS", 30 * 24 * 3600),
            local_dc=_env("CASSANDRA_LOCAL_DC", "datacenter1"),
        )
        return cls(
            postgres=postgres,
            cassandra=cassandra,
            cassandra_enabled=_env("CASSANDRA_ENABLED", "true").lower() == "true",
            weather_latitude=_env_float("WEATHER_LATITUDE", 48.8566),
            weather_longitude=_env_float("WEATHER_LONGITUDE", 2.3522),
            http_retries=_env_int("HTTP_RETRIES", 3),
            http_backoff_seconds=_env_float("HTTP_BACKOFF_SECONDS", 2.0),
            interval_seconds=_env_int("ETL_INTERVAL_SECONDS", 300),
        )
