from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest
from fastapi.testclient import TestClient

from backend.app import main
from backend.app.filters import VehicleFilters
from backend.app.repository import CassandraUnavailable

NOW = datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
VEHICLE = {
    "bike_id": "b1", "vehicle_type_id": "dott_bicycle", "lat": 48.85, "lon": 2.35,
    "battery_pct": 14.0, "range_km": 7.3, "is_disabled": False, "is_reserved": False,
    "is_available": True, "status": "available", "battery_level": "critical",
    "last_reported": NOW, "snapshot_ts": NOW,
}
KPIS = {"total": 10, "available": 8, "available_pct": 80.0, "disabled": 1, "reserved": 1,
        "critical": 2, "low": 3, "avg_battery_pct": 52.1, "avg_range_km": 38.0, "snapshot_ts": NOW}
INGESTION = {"last_run_at": NOW, "last_run_status": "success", "last_success_at": NOW,
             "vehicles_kept": 10, "age_seconds": 42.0, "error": None}


@pytest.fixture
def repo():
    fake = MagicMock()
    fake.ping_postgres.return_value = True
    fake.ping_cassandra.return_value = "ok"
    fake.list_vehicles.return_value = (1, [VEHICLE])
    fake.get_vehicle.return_value = VEHICLE
    fake.kpis.return_value = KPIS
    fake.last_ingestion.return_value = INGESTION
    main.app.dependency_overrides[main.get_repository] = lambda: fake
    main.app.state.repository = fake
    yield fake
    main.app.dependency_overrides.clear()
    del main.app.state.repository


@pytest.fixture
def client(repo):
    return TestClient(main.app, raise_server_exceptions=False)


@pytest.mark.parametrize("pg, cass, code, status", [
    (True, "ok", 200, "ok"),
    (True, "disabled", 200, "ok"),
    (True, "down", 200, "degraded"),
    (False, "ok", 503, "down"),
])
def test_health(client, repo, pg, cass, code, status):
    repo.ping_postgres.return_value = pg
    repo.ping_cassandra.return_value = cass
    response = client.get("/api/health")
    assert response.status_code == code
    assert response.json()["status"] == status


def test_list_vehicles_with_filters(client, repo):
    response = client.get("/api/vehicles", params={"battery_max": 20, "available": "true", "limit": 5})
    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 1 and body["items"][0]["bike_id"] == "b1"
    filters, limit, offset = repo.list_vehicles.call_args.args
    assert filters == VehicleFilters(battery_max=20, available=True)
    assert (limit, offset) == (5, 0)


@pytest.mark.parametrize("params", [
    {"battery_min": 50, "battery_max": 20},
    {"range_min": 30, "range_max": 10},
    {"battery_max": 150},
    {"status": "lost"},
    {"limit": 0},
])
def test_invalid_filters_rejected(client, params):
    assert client.get("/api/vehicles", params=params).status_code == 422


def test_get_vehicle(client, repo):
    assert client.get("/api/vehicles/b1").json()["battery_level"] == "critical"
    repo.get_vehicle.return_value = None
    assert client.get("/api/vehicles/unknown").status_code == 404


def test_vehicle_history(client, repo):
    repo.vehicle_history.return_value = [{"snapshot_ts": NOW, "lat": 48.8, "lon": 2.3, "battery_pct": 50.0,
                                          "range_km": 30.0, "status": "available", "battery_level": "ok"}]
    assert client.get("/api/vehicles/b1/history?limit=10").json()[0]["battery_pct"] == 50.0
    repo.vehicle_history.side_effect = CassandraUnavailable("down")
    assert client.get("/api/vehicles/b1/history").status_code == 503


def test_kpis_and_stats(client, repo):
    assert client.get("/api/kpis?battery_level=critical").json()["critical"] == 2
    assert repo.kpis.call_args.args[0].battery_level == "critical"
    bucket = [{"label": "0-10 %", "min": 0, "max": 10, "count": 3}]
    repo.battery_distribution.return_value = bucket
    repo.range_distribution.return_value = bucket
    repo.count_by.return_value = [{"key": "available", "count": 9}]
    assert client.get("/api/stats/battery-distribution").json() == bucket
    assert client.get("/api/stats/range-distribution").json()[0]["count"] == 3
    for path, column in [("status", "status"), ("vehicle-types", "vehicle_type_id"),
                         ("battery-levels", "battery_level")]:
        assert client.get(f"/api/stats/{path}").json()[0]["count"] == 9
        assert repo.count_by.call_args.args[0] == column


def test_kpi_history(client, repo):
    repo.kpi_history.return_value = [{**KPIS, "snapshot_ts": NOW, "temperature_c": 4.0,
                                      "precipitation_mm": 0.0}]
    response = client.get("/api/history/kpis", params={"from": "2026-12-05T00:00:00Z"})
    assert response.status_code == 200 and response.json()[0]["temperature_c"] == 4.0
    bad = client.get("/api/history/kpis", params={"from": "2026-12-06T00:00:00Z",
                                                  "to": "2026-12-05T00:00:00Z"})
    assert bad.status_code == 422


def test_meta_weather_types(client, repo):
    assert client.get("/api/meta/last-ingestion").json()["age_seconds"] == 42.0
    repo.vehicle_types.return_value = [{"vehicle_type_id": "dott_bicycle", "form_factor": "bicycle",
                                        "propulsion_type": "electric_assist", "max_range_km": 100.0}]
    assert client.get("/api/vehicle-types").json()[0]["form_factor"] == "bicycle"
    repo.current_weather.return_value = {"observed_at": NOW, "temperature_c": 3.9, "humidity_pct": 80,
                                         "precipitation_mm": 0, "wind_speed_kmh": 7.9}
    assert client.get("/api/weather/current").json()["temperature_c"] == 3.9
    repo.current_weather.return_value = None
    assert client.get("/api/weather/current").status_code == 404


def test_database_error_returns_503(client, repo):
    repo.kpis.side_effect = RuntimeError("connection refused")
    response = client.get("/api/kpis")
    assert response.status_code == 503
    assert "connection" not in response.text


def test_metrics_exposes_business_gauges(client, repo):
    client.get("/api/kpis")
    text = client.get("/metrics").text
    assert "mobility_vehicles_critical 2.0" in text
    assert "mobility_last_ingestion_age_seconds 42.0" in text
    assert "mobility_postgres_up 1.0" in text
    assert 'http_requests_total{handler="/api/kpis"' in text


def test_metrics_when_postgres_down(client, repo):
    repo.ping_postgres.return_value = False
    assert "mobility_postgres_up 0.0" in client.get("/metrics").text
    repo.last_ingestion.assert_not_called()


def test_metrics_survive_errors(client, repo):
    repo.ping_postgres.side_effect = RuntimeError("boom")
    assert client.get("/metrics").status_code == 200
