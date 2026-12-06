"""Point d'entrée : `python -m data_pipeline [--once]`.

- `--once` : une seule collecte (utilisé par le CronJob Kubernetes) ;
- sans option : boucle toutes les ETL_INTERVAL_SECONDS (dev / docker-compose).
"""
from __future__ import annotations

import argparse
import logging
import time

from dotenv import load_dotenv

from data_pipeline.config import Settings
from data_pipeline.load_cassandra import CassandraLoader
from data_pipeline.load_postgres import PostgresLoader
from data_pipeline.pipeline import STATUS_FAILED, run_once

logger = logging.getLogger("data_pipeline")


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - câblage I/O réel
    load_dotenv()
    parser = argparse.ArgumentParser(description="ETL Urban Mobility")
    parser.add_argument("--once", action="store_true", help="une seule collecte puis sortie")
    args = parser.parse_args(argv)
    logging.basicConfig(level=logging.INFO,
                        format="%(asctime)s %(levelname)s %(name)s - %(message)s")

    settings = Settings.from_env()
    postgres = PostgresLoader.from_conninfo(settings.postgres.conninfo)
    postgres.ensure_schema()

    cassandra = None
    if settings.cassandra_enabled:
        try:
            cassandra = CassandraLoader.connect(settings.cassandra)
            cassandra.ensure_schema()
        except Exception:  # noqa: BLE001
            logger.exception("Cassandra injoignable : historisation désactivée pour ce processus")
            cassandra = None

    try:
        while True:
            result = run_once(settings, postgres, cassandra)
            if args.once:
                return 1 if result.status == STATUS_FAILED else 0
            time.sleep(settings.interval_seconds)
    finally:
        if cassandra is not None:
            cassandra.close()


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
