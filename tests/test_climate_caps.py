"""Indoor vs hydro climate icon, fan support, and entity wiring."""

from __future__ import annotations

from pathlib import Path

from climate_caps import (
    HYDRO_FAN_MODE_ERROR,
    HYDRO_HVAC_MODE_ERROR,
    climate_feature_names,
    climate_hvac_mode_names,
    climate_icon,
    climate_supports_fan,
    hydro_requested_mode_allowed,
)

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "zhonghong_b17_lan"


def test_icon_and_fan_support_follow_unit_type() -> None:
    assert climate_icon(is_hydro=False) == "mdi:air-conditioner"
    assert climate_icon(is_hydro=True) == "mdi:heating-coil"
    assert climate_supports_fan(is_hydro=False) is True
    assert climate_supports_fan(is_hydro=True) is False
    assert "FAN_MODE" in climate_feature_names(is_hydro=False)
    assert "FAN_MODE" not in climate_feature_names(is_hydro=True)
    assert climate_feature_names(is_hydro=True) == (
        "TARGET_TEMPERATURE",
        "TURN_OFF",
        "TURN_ON",
    )
    assert climate_hvac_mode_names(is_hydro=False) == (
        "AUTO",
        "COOL",
        "HEAT",
        "DRY",
        "FAN_ONLY",
        "OFF",
    )
    hydro_modes = climate_hvac_mode_names(is_hydro=True)
    assert hydro_modes == ("HEAT", "OFF")
    assert "FAN_ONLY" not in hydro_modes
    assert "DRY" not in hydro_modes
    assert "COOL" not in hydro_modes
    assert "AUTO" not in hydro_modes
    assert HYDRO_FAN_MODE_ERROR == "水模块不支持风速控制"
    assert HYDRO_HVAC_MODE_ERROR == "水模块仅支持制热和关闭"
    assert hydro_requested_mode_allowed(None) is True
    assert hydro_requested_mode_allowed("heat") is True
    assert hydro_requested_mode_allowed("OFF") is True
    assert hydro_requested_mode_allowed("cool") is False
    assert hydro_requested_mode_allowed("auto") is False
    assert hydro_requested_mode_allowed("dry") is False
    assert hydro_requested_mode_allowed("fan_only") is False


def test_climate_platform_wires_dynamic_icon_features_and_object_id() -> None:
    source = (ROOT / "climate.py").read_text(encoding="utf-8")
    assert "@property\n    def icon(self) -> str:" in source
    assert "climate_icon(is_hydro=self.runtime.is_hydro_unit(self._device))" in source
    assert (
        "@property\n    def supported_features(self) -> ClimateEntityFeature:" in source
    )
    assert "ClimateEntityFeature.FAN_MODE" in source
    assert "return None" in source
    assert "return []" in source
    assert 'suggested_entity_id("climate", device.addr_out, device.addr_in)' in source
    assert "_attr_unique_id" in source
    assert "_attr_hvac_modes" not in source
    assert "@property\n    def hvac_modes(self) -> list[HVACMode]:" in source
    assert "climate_hvac_mode_names(" in source
    assert "if self.runtime.is_hydro_unit(self._device):" in source
    assert "return HVACMode.HEAT" in source
    assert "raise HomeAssistantError(HYDRO_FAN_MODE_ERROR)" in source
    assert "raise HomeAssistantError(HYDRO_HVAC_MODE_ERROR)" in source
    assert "HVACMode.HEAT" in source
    assert "HVACMode.OFF" in source


def test_companion_entities_keep_unique_id_and_set_kongtiao_object_id() -> None:
    climate = (ROOT / "climate.py").read_text(encoding="utf-8")
    sensor = (ROOT / "sensor.py").read_text(encoding="utf-8")
    binary = (ROOT / "binary_sensor.py").read_text(encoding="utf-8")
    entity = (ROOT / "entity.py").read_text(encoding="utf-8")
    assert (
        "{runtime.entry.entry_id}_climate_{device.addr_out}_{device.addr_in}" in climate
    )
    assert (
        "{runtime.entry.entry_id}_fault_code_{device.addr_out}_{device.addr_in}"
        in sensor
    )
    assert (
        "{runtime.entry.entry_id}_fault_desc_{device.addr_out}_{device.addr_in}"
        in sensor
    )
    assert "{runtime.entry.entry_id}_fault_{device.addr_out}_{device.addr_in}" in binary
    assert 'suggested_entity_id(\n            "sensor"' in sensor
    assert '"fault_code"' in sensor
    assert '"fault_description"' in sensor
    assert 'suggested_entity_id(\n            "binary_sensor"' in binary
    assert 'name=f"空调 {device.addr_out:02d}-{device.addr_in:02d}"' in entity


def test_runtime_snapshot_includes_entity_id() -> None:
    runtime = (ROOT / "runtime.py").read_text(encoding="utf-8")
    names = (ROOT / "names.py").read_text(encoding="utf-8")
    assert '"entity_id": getattr(climate_entity, "entity_id", None)' in names
    assert '"entity_id": identity.get("entity_id")' in runtime
