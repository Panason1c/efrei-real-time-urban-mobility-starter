from datetime import UTC, datetime

import pytest

SNAPSHOT_TS = datetime(2026, 12, 6, 10, 15, tzinfo=UTC)
REPORTED = int(datetime(2026, 12, 6, 10, 10, tzinfo=UTC).timestamp())


def make_bike(**overrides):
    bike = {
        "bike_id": "bike-1",
        "vehicle_type_id": "dott_bicycle",
        "lat": 48.8566,
        "lon": 2.3522,
        "current_fuel_percent": 0.64,
        "current_range_meters": 48026,
        "is_disabled": False,
        "is_reserved": False,
        "last_reported": REPORTED,
    }
    bike.update(overrides)
    return bike


@pytest.fixture
def snapshot_ts():
    return SNAPSHOT_TS
