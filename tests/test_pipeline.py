from unittest.mock import MagicMock

from data_pipeline import extract, pipeline
from data_pipeline.config import Settings
from tests.conftest import SNAPSHOT_TS, make_bike

WEATHER = {"utc_offset_seconds": 3600,
           "current": {"time": "2026-12-06T11:00", "temperature_2m": 4.0}}


def _dott(**_):
    return extract.RawDottData(vehicles=[make_bike()], vehicle_types=[], source_updated_at=None)


def _run(postgres, cassandra, fetch_dott=_dott, fetch_weather=lambda *a, **k: WEATHER):
    postgres.start_run.return_value = 7
    return pipeline.run_once(Settings(), postgres, cassandra, fetch_dott=fetch_dott,
                             fetch_weather=fetch_weather, now=lambda: SNAPSHOT_TS)


def test_run_success():
    postgres, cassandra = MagicMock(), MagicMock()
    result = _run(postgres, cassandra)
    assert result.status == pipeline.STATUS_SUCCESS
    assert result.kpis["total"] == 1
    kwargs = postgres.load_snapshot.call_args.kwargs
    assert kwargs["weather"].temperature_c == 4.0
    cassandra.load_snapshot.assert_called_once()
    postgres.finish_run.assert_called_once_with(7, SNAPSHOT_TS, "success", result.report, None)


def test_run_partial_when_weather_and_cassandra_fail():
    def no_weather(*a, **k):
        raise extract.ExtractionError("meteo down")

    postgres, cassandra = MagicMock(), MagicMock()
    cassandra.load_snapshot.side_effect = RuntimeError("cassandra down")
    result = _run(postgres, cassandra, fetch_weather=no_weather)
    assert result.status == pipeline.STATUS_PARTIAL
    assert "meteo down" in result.error and "cassandra down" in result.error
    assert postgres.load_snapshot.call_args.kwargs["weather"] is None


def test_run_without_cassandra():
    assert _run(MagicMock(), None).status == pipeline.STATUS_SUCCESS


def test_run_failed_when_dott_unavailable():
    def no_dott(**_):
        raise extract.ExtractionError("dott down")

    postgres = MagicMock()
    result = _run(postgres, None, fetch_dott=no_dott)
    assert result.status == pipeline.STATUS_FAILED
    postgres.load_snapshot.assert_not_called()
    assert postgres.finish_run.call_args.args[2] == "failed"


def test_settings_from_env(monkeypatch):
    monkeypatch.setenv("POSTGRES_HOST", "db")
    monkeypatch.setenv("POSTGRES_PASSWORD", "secret")
    monkeypatch.setenv("CASSANDRA_HOSTS", "c0, c1,,c2")
    monkeypatch.setenv("CASSANDRA_ENABLED", "false")
    monkeypatch.setenv("ETL_INTERVAL_SECONDS", "60")
    s = Settings.from_env()
    assert s.cassandra.hosts == ("c0", "c1", "c2")
    assert not s.cassandra_enabled and s.interval_seconds == 60
    assert "host=db" in s.postgres.conninfo and "password=secret" in s.postgres.conninfo
