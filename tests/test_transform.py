from datetime import UTC, datetime

import pandas as pd

from data_pipeline import transform
from tests.conftest import REPORTED, make_bike


def test_transform_nominal(snapshot_ts):
    df, report = transform.transform_vehicles([make_bike()], snapshot_ts)
    row = df.iloc[0]
    assert list(df.columns) == transform.VEHICLE_COLUMNS
    assert row["battery_pct"] == 64.0
    assert row["range_km"] == 48.03
    assert row["is_available"]
    assert row["status"] == "available"
    assert row["battery_level"] == "ok"
    assert row["last_reported"] == pd.Timestamp(REPORTED, unit="s", tz="UTC")
    assert report.kept_count == 1 and report.raw_count == 1


def test_transform_empty_feed(snapshot_ts):
    df, report = transform.transform_vehicles([], snapshot_ts)
    assert df.empty
    assert list(df.columns) == transform.VEHICLE_COLUMNS
    assert report.notes


def test_missing_ids_are_dropped(snapshot_ts):
    raw = [make_bike(bike_id=None), make_bike(bike_id="  "), make_bike(bike_id="ok")]
    df, report = transform.transform_vehicles(raw, snapshot_ts)
    assert df["bike_id"].tolist() == ["ok"]
    assert report.missing_id == 2


def test_duplicates_keep_most_recent(snapshot_ts):
    raw = [
        make_bike(current_fuel_percent=0.10, last_reported=REPORTED - 600),
        make_bike(current_fuel_percent=0.90, last_reported=REPORTED),
    ]
    df, report = transform.transform_vehicles(raw, snapshot_ts)
    assert len(df) == 1
    assert df.iloc[0]["battery_pct"] == 90.0
    assert report.duplicates == 1


def test_invalid_coordinates_dropped(snapshot_ts):
    raw = [
        make_bike(bike_id="a", lat=None),
        make_bike(bike_id="b", lat=45.76, lon=4.83),   # Lyon
        make_bike(bike_id="c", lon="x"),
        make_bike(bike_id="d"),
    ]
    df, report = transform.transform_vehicles(raw, snapshot_ts)
    assert df["bike_id"].tolist() == ["d"]
    assert report.invalid_coordinates == 3


def test_invalid_values_become_null(snapshot_ts):
    raw = [make_bike(current_fuel_percent=3.5e3, current_range_meters=-5,
                     last_reported=REPORTED + 10 * 3600)]
    df, report = transform.transform_vehicles(raw, snapshot_ts)
    row = df.iloc[0]
    assert pd.isna(row["battery_pct"]) and row["battery_level"] == "unknown"
    assert pd.isna(row["range_km"])
    assert pd.isna(row["last_reported"])
    assert (report.invalid_battery, report.invalid_range, report.invalid_last_reported) == (1, 1, 1)


def test_missing_columns_and_flags(snapshot_ts):
    raw = [{"bike_id": "x", "lat": 48.85, "lon": 2.35, "is_disabled": "true"}]
    df, _ = transform.transform_vehicles(raw, snapshot_ts)
    row = df.iloc[0]
    assert row["vehicle_type_id"] == "unknown"
    assert row["is_disabled"] and not row["is_reserved"]
    assert row["status"] == "disabled" and not row["is_available"]


def test_vehicle_types():
    raw = [{"vehicle_type_id": "dott_bicycle", "form_factor": "bicycle",
            "propulsion_type": "electric_assist", "max_range_meters": 100000},
           {"vehicle_type_id": "dott_bicycle"}, {"form_factor": "scooter"}]
    df = transform.transform_vehicle_types(raw)
    assert len(df) == 1
    assert df.iloc[0]["max_range_km"] == 100.0


def test_vehicle_types_empty_or_partial():
    assert transform.transform_vehicle_types([]).empty
    df = transform.transform_vehicle_types([{"vehicle_type_id": "t"}])
    assert pd.isna(df.iloc[0]["max_range_km"])


def test_weather_converted_to_utc(snapshot_ts):
    payload = {"utc_offset_seconds": 3600,
               "current": {"time": "2026-12-06T11:00", "temperature_2m": 3.9,
                           "relative_humidity_2m": 80, "precipitation": 0.0,
                           "wind_speed_10m": "bad"}}
    obs = transform.transform_weather(payload, snapshot_ts)
    assert obs.observed_at == datetime(2026, 12, 6, 10, 0, tzinfo=UTC)
    assert obs.temperature_c == 3.9 and obs.humidity_pct == 80
    assert obs.wind_speed_kmh is None


def test_weather_invalid_time_and_bounds(snapshot_ts):
    obs = transform.transform_weather({"current": {"time": "??", "temperature_2m": 99}}, snapshot_ts)
    assert obs.observed_at == snapshot_ts
    assert obs.temperature_c is None


def test_compute_kpis(snapshot_ts):
    raw = [
        make_bike(bike_id="a", current_fuel_percent=0.10),
        make_bike(bike_id="b", current_fuel_percent=0.30, is_reserved=True),
        make_bike(bike_id="c", current_fuel_percent=0.80, is_disabled=True),
    ]
    df, _ = transform.transform_vehicles(raw, snapshot_ts)
    kpis = transform.compute_kpis(df)
    assert kpis == {"total": 3, "available": 1, "disabled": 1, "reserved": 1, "critical": 1,
                    "low": 1, "avg_battery_pct": 40.0, "avg_range_km": 48.03}


def test_compute_kpis_empty():
    kpis = transform.compute_kpis(pd.DataFrame(columns=transform.VEHICLE_COLUMNS))
    assert kpis["total"] == 0 and kpis["avg_battery_pct"] is None
