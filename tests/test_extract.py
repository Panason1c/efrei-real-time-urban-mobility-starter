import pytest

from data_pipeline import extract
from starter.api import dott_api, weather_api


def test_with_retries_succeeds_after_failures():
    calls, sleeps = [], []

    def flaky():
        calls.append(1)
        if len(calls) < 3:
            raise dott_api.GBFSError("boom")
        return "ok"

    result = extract.with_retries(flaky, retries=3, backoff_seconds=1,
                                  retry_on=(dott_api.GBFSError,), sleep=sleeps.append)
    assert result == "ok"
    assert sleeps == [1, 2]


def test_with_retries_gives_up():
    def always_fail():
        raise dott_api.GBFSError("down")

    with pytest.raises(extract.ExtractionError):
        extract.with_retries(always_fail, retries=2, backoff_seconds=0,
                             retry_on=(dott_api.GBFSError,), sleep=lambda _: None)


def _fake_feeds(monkeypatch, feeds):
    def get_feed(name):
        value = feeds[name]
        if isinstance(value, Exception):
            raise value
        return value
    monkeypatch.setattr(dott_api, "get_feed", get_feed)


def test_fetch_dott(monkeypatch):
    _fake_feeds(monkeypatch, {
        "free_bike_status": {"last_updated": 1796547486, "data": {"bikes": [{"bike_id": "a"}]}},
        "vehicle_types": {"data": {"vehicle_types": [{"vehicle_type_id": "t"}]}},
    })
    raw = extract.fetch_dott(retries=1)
    assert raw.vehicles == [{"bike_id": "a"}]
    assert raw.vehicle_types == [{"vehicle_type_id": "t"}]
    assert raw.source_updated_at is not None


def test_fetch_dott_without_vehicle_types(monkeypatch):
    _fake_feeds(monkeypatch, {
        "free_bike_status": {"data": {"bikes": []}},
        "vehicle_types": dott_api.GBFSError("absent"),
    })
    raw = extract.fetch_dott(retries=1)
    assert raw.vehicle_types == [] and raw.source_updated_at is None


def test_fetch_dott_invalid_bikes(monkeypatch):
    _fake_feeds(monkeypatch, {"free_bike_status": {"data": {"bikes": "oops"}}})
    with pytest.raises(extract.ExtractionError):
        extract.fetch_dott(retries=1)


def test_fetch_weather(monkeypatch):
    monkeypatch.setattr(weather_api, "get_current_weather",
                        lambda latitude, longitude: {"current": {"lat": latitude}})
    assert extract.fetch_weather(1.0, 2.0, retries=1) == {"current": {"lat": 1.0}}
