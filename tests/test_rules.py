import math

import pytest

from data_pipeline import rules


@pytest.mark.parametrize("value, expected", [
    (None, rules.LEVEL_UNKNOWN),
    (math.nan, rules.LEVEL_UNKNOWN),
    (0.0, rules.LEVEL_CRITICAL),
    (19.9, rules.LEVEL_CRITICAL),
    (20.0, rules.LEVEL_LOW),
    (39.9, rules.LEVEL_LOW),
    (40.0, rules.LEVEL_OK),
    (100.0, rules.LEVEL_OK),
])
def test_battery_level_thresholds(value, expected):
    assert rules.battery_level(value) == expected


@pytest.mark.parametrize("disabled, reserved, available, status", [
    (False, False, True, rules.STATUS_AVAILABLE),
    (False, True, False, rules.STATUS_RESERVED),
    (True, False, False, rules.STATUS_DISABLED),
    (True, True, False, rules.STATUS_DISABLED),
])
def test_availability_and_status(disabled, reserved, available, status):
    assert rules.is_available(disabled, reserved) is available
    assert rules.vehicle_status(disabled, reserved) == status


@pytest.mark.parametrize("raw, expected", [
    (0.64, 64.0),
    (1, 100.0),
    (0, 0.0),
    (55, 55.0),
    ("0.5", 50.0),
    (-0.1, None),
    (150, None),
    (None, None),
    (True, None),
    ("abc", None),
    (math.nan, None),
])
def test_normalize_battery(raw, expected):
    assert rules.normalize_battery(raw) == expected
