from collections import namedtuple
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

from backend.app.filters import VehicleFilters
from backend.app.repository import CassandraUnavailable, Repository, fill_buckets


class FakePool:
    """Pool psycopg minimal : renvoie les résultats programmés et mémorise les requêtes."""

    def __init__(self, *results):
        self.results = list(results)
        self.queries = []
        self.fail = False

    def connection(self):
        pool = self
        conn = MagicMock()
        cursor = MagicMock()

        def execute(sql, args):
            if pool.fail:
                raise RuntimeError("db down")
            pool.queries.append((" ".join(sql.split()), list(args)))

        cursor.execute.side_effect = execute
        cursor.fetchall.side_effect = lambda: pool.results.pop(0) if pool.results else []
        conn.cursor.return_value.__enter__.return_value = cursor
        conn.__enter__.return_value = conn
        return conn


def test_filters_where_clause():
    filters = VehicleFilters(battery_max=20, available=True, vehicle_type="dott_bicycle")
    where, args = filters.where("x IS NOT NULL")
    assert where == ("WHERE battery_pct < %s AND is_available = %s AND vehicle_type_id = %s "
                     "AND x IS NOT NULL")
    assert args == [20, True, "dott_bicycle"]
    assert VehicleFilters().where() == ("", [])


def test_fill_buckets():
    buckets = fill_buckets([{"bucket": 1, "count": 5}, {"bucket": 9, "count": 2}], 10, "%")
    assert len(buckets) == 10
    assert buckets[0] == {"label": "0-10 %", "min": 0, "max": 10, "count": 0}
    assert buckets[1]["count"] == 5
    assert buckets[9]["label"] == "≥ 90 %" and buckets[9]["count"] == 2


def test_list_vehicles():
    pool = FakePool([{"n": 2}], [{"bike_id": "a"}, {"bike_id": "b"}])
    total, items = Repository(pool).list_vehicles(VehicleFilters(battery_max=20), 10, 5)
    assert total == 2 and len(items) == 2
    assert "WHERE battery_pct < %s" in pool.queries[1][0]
    assert pool.queries[1][1] == [20, 10, 5]


def test_get_vehicle():
    pool = FakePool([{"bike_id": "a"}], [])
    repo = Repository(pool)
    assert repo.get_vehicle("a") == {"bike_id": "a"}
    assert repo.get_vehicle("zz") is None


def test_kpis():
    row = {"total": 4, "available": 3, "disabled": 1, "reserved": 0, "critical": 1, "low": 1,
           "avg_battery_pct": 50.0, "avg_range_km": 30.0, "snapshot_ts": None}
    kpis = Repository(FakePool([row])).kpis(VehicleFilters())
    assert kpis["available_pct"] == 75.0 and kpis["critical"] == 1
    empty = Repository(FakePool([{"total": 0}])).kpis(VehicleFilters())
    assert empty["total"] == 0 and empty["available_pct"] is None


def test_distributions():
    pool = FakePool([{"bucket": 0, "count": 3}], [])
    repo = Repository(pool)
    assert repo.battery_distribution(VehicleFilters(available=True))[0]["count"] == 3
    assert repo.range_distribution(VehicleFilters())[0]["label"] == "0-10 km"
    sql, args = pool.queries[0]
    assert "FLOOR(battery_pct / %s)" in sql and "battery_pct IS NOT NULL" in sql
    assert args == [10, True]


def test_count_by():
    pool = FakePool([{"key": "available", "count": 3}])
    assert Repository(pool).count_by("status", VehicleFilters())[0]["count"] == 3
    with pytest.raises(ValueError):
        Repository(pool).count_by("password; DROP TABLE x", VehicleFilters())


def test_kpi_history_default_period():
    pool = FakePool([{"snapshot_ts": 1}])
    Repository(pool).kpi_history(None, None, 100)
    start, end, limit = pool.queries[0][1]
    assert end - start == timedelta(hours=24) and limit == 100


def test_last_ingestion():
    finished = datetime.now(UTC) - timedelta(minutes=2)
    pool = FakePool([{"started_at": finished, "status": "partial", "vehicles_kept": 9, "error": "x"}],
                    [{"finished_at": finished}])
    info = Repository(pool).last_ingestion()
    assert info["last_run_status"] == "partial"
    assert 100 < info["age_seconds"] < 200


def test_last_ingestion_empty():
    info = Repository(FakePool([], [])).last_ingestion()
    assert info["last_run_at"] is None and info["age_seconds"] is None


def test_weather_and_types():
    pool = FakePool([{"temperature_c": 4}], [{"vehicle_type_id": "t"}])
    repo = Repository(pool)
    assert repo.current_weather() == {"temperature_c": 4}
    assert repo.vehicle_types() == [{"vehicle_type_id": "t"}]


def test_ping_postgres():
    pool = FakePool([{"ok": 1}])
    assert Repository(pool).ping_postgres() is True
    pool.fail = True
    assert Repository(pool).ping_postgres() is False


def test_cassandra_ping_and_history():
    assert Repository(FakePool()).ping_cassandra() == "disabled"
    with pytest.raises(CassandraUnavailable):
        Repository(FakePool()).vehicle_history("a", 10)

    Row = namedtuple("Row", "snapshot_ts battery_pct")
    session = MagicMock()
    session.execute.return_value = [Row(datetime(2026, 12, 6, 9, 0), 50.0)]
    repo = Repository(FakePool(), session, keyspace="ks")
    assert repo.ping_cassandra() == "ok"
    assert repo.vehicle_history("a", 10) == [
        {"snapshot_ts": datetime(2026, 12, 6, 9, 0, tzinfo=UTC), "battery_pct": 50.0}]
    assert "ks.vehicle_snapshots_by_vehicle" in session.execute.call_args.args[0]

    session.execute.side_effect = RuntimeError("timeout")
    assert repo.ping_cassandra() == "down"
    with pytest.raises(CassandraUnavailable):
        repo.vehicle_history("a", 10)


def test_cassandra_lazy_reconnection():
    """Cassandra pas prêt au démarrage de l'API : nouvel essai après le délai, puis connexion."""
    now = [0.0]
    session = MagicMock()
    attempts = iter([None, session])
    factory = MagicMock(side_effect=lambda: next(attempts))
    repo = Repository(FakePool(), cassandra_factory=factory, retry_seconds=30, clock=lambda: now[0])

    assert repo.ping_cassandra() == "down"          # 1re tentative : échec
    assert repo.ping_cassandra() == "down"          # pas de nouvel essai avant 30 s
    assert factory.call_count == 1
    now[0] = 31
    assert repo.ping_cassandra() == "ok"            # 2e tentative : connecté
    assert repo.cassandra_session() is session
    assert factory.call_count == 2
