"""Climate/protocol mode and fan mapping tests."""

from __future__ import annotations

from climate_maps import (
    PROTOCOL_FAN_BYTES,
    PROTOCOL_MODE_BYTES,
    protocol_fan_from_ha,
    protocol_mode_from_hvac,
)
from zhong_hong_b17_hvac.protocol import StatusFanMode, StatusOperation


def test_fan_only_maps_to_protocol_byte_0x04() -> None:
    assert protocol_mode_from_hvac("fan_only") == "FAN_ONLY"
    assert protocol_mode_from_hvac("FAN_ONLY") == "FAN_ONLY"
    assert PROTOCOL_MODE_BYTES["FAN_ONLY"] == 0x04
    assert StatusOperation.FAN_ONLY.value == 0x04


def test_all_hvac_modes_map_to_protocol() -> None:
    assert protocol_mode_from_hvac("cool") == "COOL"
    assert protocol_mode_from_hvac("heat") == "HEAT"
    assert protocol_mode_from_hvac("dry") == "DRY"
    assert protocol_mode_from_hvac("auto") == "AUTO"
    assert protocol_mode_from_hvac("off") is None
    assert StatusOperation.COOL.value == 0x01
    assert StatusOperation.DRY.value == 0x02
    assert StatusOperation.HEAT.value == 0x08
    assert StatusOperation.AUTO.value == 0x00


def test_fan_modes_including_auto_0x00() -> None:
    assert protocol_fan_from_ha("auto") == "AUTO"
    assert protocol_fan_from_ha("low") == "LOW"
    assert protocol_fan_from_ha("medium") == "MID"
    assert protocol_fan_from_ha("high") == "HIGH"
    assert protocol_fan_from_ha("medium_high") == "MIDHIGH"
    assert protocol_fan_from_ha("medium_low") == "MIDLOW"
    assert protocol_fan_from_ha(None) is None
    assert protocol_fan_from_ha("not-a-mode") is None
    assert PROTOCOL_FAN_BYTES["AUTO"] == 0x00
    assert StatusFanMode.AUTO.value == 0x00
    assert StatusFanMode.LOW.value == 0x04
    assert StatusFanMode.MID.value == 0x02
    assert StatusFanMode.HIGH.value == 0x01
