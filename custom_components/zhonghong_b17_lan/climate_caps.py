"""Climate icon and capability helpers that do not import Home Assistant."""

from __future__ import annotations

INDOOR_ICON = "mdi:air-conditioner"
HYDRO_ICON = "mdi:heating-coil"

BASE_FEATURE_NAMES = ("TARGET_TEMPERATURE", "TURN_OFF", "TURN_ON")
FAN_FEATURE_NAME = "FAN_MODE"
INDOOR_HVAC_MODE_NAMES = ("AUTO", "COOL", "HEAT", "DRY", "FAN_ONLY", "OFF")
HYDRO_HVAC_MODE_NAMES = ("HEAT", "OFF")
HYDRO_FAN_MODE_ERROR = "水模块不支持风速控制"
HYDRO_HVAC_MODE_ERROR = "水模块仅支持制热和关闭"
HYDRO_ALLOWED_CONTROL_MODES = ("heat", "off")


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


def climate_hvac_mode_names(*, is_hydro: bool) -> tuple[str, ...]:
    """Return HVAC mode names. Hydro units only advertise heat and off."""
    return HYDRO_HVAC_MODE_NAMES if is_hydro else INDOOR_HVAC_MODE_NAMES


def hydro_requested_mode_allowed(hvac_mode: str | None) -> bool:
    """Return True when a hydro unit may accept this requested HVAC mode."""
    if hvac_mode is None:
        return True
    mode = str(hvac_mode).strip().lower()
    return mode == "" or mode in HYDRO_ALLOWED_CONTROL_MODES
