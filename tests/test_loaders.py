from unittest.mock import MagicMock

import pandas as pd
import pytest

from data_pipeline import load_cassandra, load_postgres, transform
from data_pipeline.config import CassandraSettings
from tests.conftest import make_bike


@pytest.fixture
def pg():
    conn = MagicMock()
    cursor = conn.__enter__.return_value.cursor.return_value.__enter__.return_value
    cursor.fetchone.return_value = (42,)
    return load_postgres.PostgresLoader(lambda: conn), cursor


def _vehicles(snapshot_ts):
    df, _ = transform.transform_vehicles(
        [make_bike(), make_bike(bike_id="b", current_fuel_percent=None)], snapshot_ts)
    return df


def test_dataframe_rows_converts_pandas_types(snapshot_ts):
    rows = load_postgres.dataframe_rows(_vehicles(snapshot_ts), ["bike_id", "battery_pct", "snapshot_ts"])
    assert rows[0][1] == 64.0
    assert rows[1][1] is None
    assert rows[0][2] == snapshot_ts
    assert load_postgres._clean(float("nan")) is None


def test_pg_schema_and_runs(pg, snapshot_ts):
    loader, cursor = pg
    loader.ensure_schema()
    assert "CREATE TABLE IF NOT EXISTS vehicles_current" in cursor.execute.call_args.args[0]
    assert loader.start_run(snapshot_ts) == 42
    loader.finish_run(42, snapshot_ts, "success", {"raw_count": 2, "kept_count": 2}, None)
    params = cursor.execute.call_args.args[1]
    assert params[1:4] == ("success", 2, 2) and params[-1] == 42


def test_pg_load_snapshot(pg, snapshot_ts):
    loader, cursor = pg
    weather = transform.WeatherObservation(snapshot_ts, 4.0, 80, 0.0, 7.0)
    types = transform.transform_vehicle_types([{"vehicle_type_id": "dott_bicycle"}])
    loader.load_snapshot(vehicles=_vehicles(snapshot_ts), vehicle_types=types, weather=weather,
                         kpis={"total": 2}, snapshot_ts=snapshot_ts)
    assert cursor.executemany.call_count == 2
    kpi_params = cursor.execute.call_args.args[1]
    assert kpi_params["temperature_c"] == 4.0 and kpi_params["total"] == 2


def test_pg_load_snapshot_without_data(pg, snapshot_ts):
    loader, cursor = pg
    empty = pd.DataFrame(columns=transform.VEHICLE_COLUMNS)
    loader.load_snapshot(vehicles=empty, vehicle_types=transform.transform_vehicle_types([]),
                         weather=None, kpis={}, snapshot_ts=snapshot_ts)
    cursor.executemany.assert_not_called()
    assert cursor.execute.call_args.args[1]["temperature_c"] is None


def test_render_cassandra_schema():
    stmts = load_cassandra.render_schema("ks", "{'class': 'SimpleStrategy', 'replication_factor': 3}", 60)
    assert stmts[0].startswith("CREATE KEYSPACE IF NOT EXISTS ks")
    assert "'replication_factor': 3" in stmts[0]
    assert any("ks.vehicle_snapshots_by_hour" in s and "default_time_to_live = 60" in s for s in stmts)
    assert not any("{" + "keyspace}" in s for s in stmts)


def test_cassandra_load_snapshot(snapshot_ts):
    session = MagicMock()
    calls = []

    def fake_concurrent(sess, stmt, params, **kwargs):
        calls.append(params)
        return [(True, None)] * len(params)

    loader = load_cassandra.CassandraLoader(session, CassandraSettings(write_consistency="QUORUM"),
                                            fake_concurrent)
    loader.ensure_schema()
    assert session.execute.call_count == 4
    assert loader.load_snapshot(_vehicles(snapshot_ts), snapshot_ts) == 2
    assert len(calls) == 2
    assert calls[1][0][0] == snapshot_ts.replace(minute=0)
    loader.close()
    session.cluster.shutdown.assert_called_once()


def test_cassandra_failures_raise(snapshot_ts):
    loader = load_cassandra.CassandraLoader(
        MagicMock(), CassandraSettings(),
        lambda *a, **k: [(False, Exception("timeout"))])
    with pytest.raises(RuntimeError):
        loader.load_snapshot(_vehicles(snapshot_ts), snapshot_ts)


def test_cassandra_empty_snapshot(snapshot_ts):
    loader = load_cassandra.CassandraLoader(MagicMock(), CassandraSettings(), None)
    assert loader.load_snapshot(pd.DataFrame(columns=transform.VEHICLE_COLUMNS), snapshot_ts) == 0
