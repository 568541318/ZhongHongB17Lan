"""Hydro / indoor classification, temperature range, and batch-cool skip."""

from __future__ import annotations

from unit_types import (
    configured_unit_type,
    detect_hydro_from_target,
    fault_family_for_kind,
    parse_unit_types,
    resolve_unit_kind,
    should_skip_hydro_batch_cool,
    temperature_range,
)


class _Device:
    def __init__(self, addr_out: int, addr_in: int, target: float | None) -> None:
        self.addr_out = addr_out
        self.addr_in = addr_in
        self.target_temperature = target


def test_auto_detects_hydro_when_target_above_30() -> None:
    assert detect_hydro_from_target(45) is True
    assert detect_hydro_from_target(30) is False
    kind, sticky = resolve_unit_kind("auto", 45)
    assert kind == "hydro"
    assert sticky is True
    kind, sticky = resolve_unit_kind("auto", 25, previously_detected_hydro=True)
    assert kind == "hydro"
    assert sticky is True
    kind, sticky = resolve_unit_kind("auto", 26)
    assert kind == "indoor"
    assert sticky is False


def test_explicit_override_beats_auto_detect() -> None:
    kind, _sticky = resolve_unit_kind("indoor", 45)
    assert kind == "indoor"
    kind, _sticky = resolve_unit_kind("hydro", 26)
    assert kind == "hydro"
    mapping = parse_unit_types("01-02=hydro\n01-01=indoor")
    assert configured_unit_type(mapping, 1, 2) == "hydro"
    assert configured_unit_type(mapping, 1, 1) == "indoor"
    assert configured_unit_type(mapping, 1, 3) == "auto"


def test_hydro_temperature_range_defaults_and_indoor_unchanged() -> None:
    assert temperature_range("indoor") == (16.0, 30.0)
    assert temperature_range("hydro") == (20.0, 55.0)
    assert temperature_range("hydro", 18, 50) == (18.0, 50.0)


def test_batch_cool_skips_hydro_unless_explicitly_selected() -> None:
    assert (
        should_skip_hydro_batch_cool(
            is_hydro=True, explicitly_selected=False, skip_hydro=True
        )
        is True
    )
    assert (
        should_skip_hydro_batch_cool(
            is_hydro=True, explicitly_selected=True, skip_hydro=True
        )
        is False
    )
    assert (
        should_skip_hydro_batch_cool(
            is_hydro=False, explicitly_selected=False, skip_hydro=True
        )
        is False
    )


def test_fault_family_follows_resolved_kind() -> None:
    assert fault_family_for_kind("hydro") == "hydro"
    assert fault_family_for_kind("indoor") == "vrf"


def test_filter_batch_targets_logic() -> None:
    indoor = _Device(1, 1, 26)
    hydro = _Device(1, 2, 45)
    kept = []
    for device in (indoor, hydro):
        kind, _ = resolve_unit_kind("auto", device.target_temperature)
        if should_skip_hydro_batch_cool(
            is_hydro=kind == "hydro",
            explicitly_selected=False,
        ):
            continue
        kept.append(device)
    assert kept == [indoor]
