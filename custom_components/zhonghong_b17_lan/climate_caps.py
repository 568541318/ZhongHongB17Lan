"""Climate icon and capability helpers that do not import Home Assistant."""

from __future__ import annotations

INDOOR_ICON = "mdi:air-conditioner"
HYDRO_ICON = "mdi:heating-coil"

BASE_FEATURE_NAMES = ("TARGET_TEMPERATURE", "TURN_OFF", "TURN_ON")
FAN_FEATURE_NAME = "FAN_MODE"


def climate_icon(*, is_hydro: bool) -> str:
    """Return the MDI icon for an indoor AC or hydro / floor-heating module."""
    return HYDRO_ICON if is_hydro else INDOOR_ICON


def climate_feature_names(*, is_hydro: bool) -> tuple[str, ...]:
    """Return ClimateEntityFeature names. Hydro units omit fan mode."""
    if is_hydro:
        return BASE_FEATURE_NAMES
    return (*BASE_FEATURE_NAMES, FAN_FEATURE_NAME)


def climate_supports_fan(*, is_hydro: bool) -> bool:
    """Hydro / floor-heating modules have no meaningful fan speed."""
    return not is_hydro
