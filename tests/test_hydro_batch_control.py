"""Hydro batch-control guards for panel / WebSocket commands."""

from __future__ import annotations

from pathlib import Path

from climate_caps import (
    HYDRO_FAN_MODE_ERROR,
    HYDRO_HVAC_MODE_ERROR,
    hydro_requested_mode_allowed,
)
from unit_types import resolve_unit_kind, should_skip_hydro_batch_cool

ROOT = Path(__file__).resolve().parents[1] / "custom_components" / "zhonghong_b17_lan"


class _Device:
    def __init__(self, addr_out: int, addr_in: int, target: float) -> None:
        self.addr_out = addr_out
        self.addr_in = addr_in
        self.target_temperature = target


def _filter_batch_targets(
    devices: list[_Device], hvac_mode: str | None
) -> list[_Device]:
    """Mirror runtime.filter_batch_targets without importing Home Assistant."""
    if hydro_requested_mode_allowed(hvac_mode):
        return list(devices)
    kept: list[_Device] = []
    for device in devices:
        kind, _sticky = resolve_unit_kind("auto", device.target_temperature)
        if should_skip_hydro_batch_cool(is_hydro=kind == "hydro"):
            continue
        kept.append(device)
    return kept


def test_filter_batch_targets_skips_hydro_on_cool_even_when_selected() -> None:
    indoor = _Device(1, 1, 26)
    hydro = _Device(1, 2, 45)
    kept = _filter_batch_targets([indoor, hydro], "cool")
    skipped = [device for device in (indoor, hydro) if device not in kept]
    assert kept == [indoor]
    assert skipped == [hydro]
    assert _filter_batch_targets([hydro], "cool") == []
    assert _filter_batch_targets([indoor, hydro], "heat") == [indoor, hydro]
    assert _filter_batch_targets([indoor, hydro], None) == [indoor, hydro]


def test_single_unit_hydro_rejects_illegal_modes_and_fan() -> None:
    source = (ROOT / "websocket_api.py").read_text(encoding="utf-8")
    runtime = (ROOT / "runtime.py").read_text(encoding="utf-8")
    assert (
        'connection.send_error(msg["id"], "invalid_mode", HYDRO_HVAC_MODE_ERROR)'
        in source
    )
    assert "invalid_fan_mode" in source
    assert "HYDRO_FAN_MODE_ERROR" in source
    assert "if not targets:" in source
    assert 'result["skipped_hydro"] = skipped_hydro' in source
    assert "hydro_requested_mode_allowed" in source
    assert 'if hydro and protocol_mode != "HEAT":' in source
    assert "if fan_mode and not hydro:" in source
    assert 'if hydro and device.current_operation != "HEAT":' in source
    assert "hydro_requested_mode_allowed(hvac_mode)" in runtime
    assert HYDRO_HVAC_MODE_ERROR == "水模块仅支持制热和关闭"
    assert HYDRO_FAN_MODE_ERROR == "水模块不支持风速控制"
    for mode in ("cool", "auto", "dry", "fan_only"):
        assert hydro_requested_mode_allowed(mode) is False
