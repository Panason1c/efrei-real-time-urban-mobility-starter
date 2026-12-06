"""Règles métier partagées (seuils de batterie, disponibilité, statut).

Disponibilité : règle simplifiée `not is_disabled and not is_reserved`.
C'est une estimation à partir des indicateurs GBFS, pas une garantie de
disponibilité commerciale (le véhicule peut être hors zone, en maintenance...).
"""
from __future__ import annotations

import math

CRITICAL_THRESHOLD = 20.0  # batterie < 20 %  -> critique (rouge)
LOW_THRESHOLD = 40.0       # 20 % <= b < 40 % -> faible (orange) ; >= 40 % -> correct (vert)

LEVEL_CRITICAL = "critical"
LEVEL_LOW = "low"
LEVEL_OK = "ok"
LEVEL_UNKNOWN = "unknown"

STATUS_AVAILABLE = "available"
STATUS_RESERVED = "reserved"
STATUS_DISABLED = "disabled"


def battery_level(battery_pct: float | None) -> str:
    if battery_pct is None or (isinstance(battery_pct, float) and math.isnan(battery_pct)):
        return LEVEL_UNKNOWN
    if battery_pct < CRITICAL_THRESHOLD:
        return LEVEL_CRITICAL
    if battery_pct < LOW_THRESHOLD:
        return LEVEL_LOW
    return LEVEL_OK


def is_available(is_disabled: bool, is_reserved: bool) -> bool:
    return not is_disabled and not is_reserved


def vehicle_status(is_disabled: bool, is_reserved: bool) -> str:
    """Un véhicule désactivé est classé « disabled » même s'il est aussi réservé."""
    if is_disabled:
        return STATUS_DISABLED
    if is_reserved:
        return STATUS_RESERVED
    return STATUS_AVAILABLE


def normalize_battery(value: float | None) -> float | None:
    """Convertit `current_fuel_percent` en pourcentage 0-100.

    - valeur dans [0, 1]   -> fraction GBFS, multipliée par 100 ;
    - valeur dans ]1, 100] -> déjà en pourcentage ;
    - sinon (négatif, > 100, absent, non numérique) -> None (invalide).
    """
    if value is None or isinstance(value, bool):
        return None
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if math.isnan(number) or number < 0 or number > 100:
        return None
    pct = number * 100 if number <= 1 else number
    return round(pct, 1)
