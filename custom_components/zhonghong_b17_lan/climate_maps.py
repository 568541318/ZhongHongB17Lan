"""HA climate mode/fan mappings that do not import Home Assistant."""

from __future__ import annotations

# Home Assistant HVACMode values -> ZhongHong protocol enum names.
HVAC_TO_PROTOCOL = {
    "auto": "AUTO",
    "cool": "COOL",
    "heat": "HEAT",
    "dry": "DRY",
    "fan_only": "FAN_ONLY",
}

PROTOCOL_TO_HVAC = {value: key for key, value in HVAC_TO_PROTOCOL.items()}

# Protocol operation bytes.
PROTOCOL_MODE_BYTES = {
    "AUTO": 0x00,
    "COOL": 0x01,
    "DRY": 0x02,
    "FAN_ONLY": 0x04,
    "HEAT": 0x08,
}

# Home Assistant fan mode -> ZhongHong protocol enum names.
FAN_TO_PROTOCOL = {
    "auto": "AUTO",
    "low": "LOW",
    "medium": "MID",
    "high": "HIGH",
    "middle": "MID",
    "medium_high": "MIDHIGH",
    "medium_low": "MIDLOW",
    "breeze": "BREEZE",
    # Driver / panel names
    "AUTO": "AUTO",
    "LOW": "LOW",
    "MID": "MID",
    "HIGH": "HIGH",
    "MIDHIGH": "MIDHIGH",
    "MIDLOW": "MIDLOW",
    "BREEZE": "BREEZE",
}

PROTOCOL_TO_FAN = {
    "AUTO": "auto",
    "LOW": "low",
    "MID": "medium",
    "HIGH": "high",
    "MIDHIGH": "medium_high",
    "MIDLOW": "medium_low",
    "BREEZE": "breeze",
}

PROTOCOL_FAN_BYTES = {
    "AUTO": 0x00,
    "HIGH": 0x01,
    "MID": 0x02,
    "MIDHIGH": 0x03,
    "LOW": 0x04,
    "MIDLOW": 0x05,
    "BREEZE": 0x06,
}


def protocol_mode_from_hvac(hvac_mode: str) -> str | None:
    """Return the driver operation name for an HA HVAC mode."""
    if hvac_mode is None:
        return None
    return HVAC_TO_PROTOCOL.get(str(hvac_mode).lower())


def protocol_fan_from_ha(fan_mode: str | None) -> str | None:
    """Return the driver fan name for an HA or driver fan mode."""
    if not fan_mode:
        return None
    return FAN_TO_PROTOCOL.get(fan_mode) or FAN_TO_PROTOCOL.get(str(fan_mode).lower())
