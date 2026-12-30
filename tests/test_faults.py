"""Fault code parsing and custom mapping tests."""

from __future__ import annotations

from faults import (
    format_error_code_hex,
    has_fault,
    parse_fault_mapping,
    resolve_fault_description,
    serialize_fault_mapping,
)


def test_unread_fault_is_not_reported_as_normal() -> None:
    assert format_error_code_hex(None) is None
    assert has_fault(None) is None
    assert resolve_fault_description(None) is None


def test_zero_fault_is_normal() -> None:
    assert format_error_code_hex(0) == "0x00"
    assert has_fault(0) is False
    assert resolve_fault_description(0) == "正常"


def test_nonzero_fault_without_mapping_is_unknown() -> None:
    assert format_error_code_hex(0x1A) == "0x1A"
    assert has_fault(0x1A) is True
    assert resolve_fault_description(0x1A) == "设备故障 (0x1A) · 请核对线控器"
    assert resolve_fault_description(0x01) == "设备故障 (0x01) · 请核对线控器"


def test_ff_fault_is_gateway_comm_loss() -> None:
    assert format_error_code_hex(0xFF) == "0xFF"
    assert has_fault(0xFF) is True
    assert "通信失联" in (resolve_fault_description(0xFF) or "")


def test_custom_mapping_overrides_unmapped_default() -> None:
    mapping = parse_fault_mapping("0x01=水流开关断开")
    assert resolve_fault_description(0x01, mapping) == "水流开关断开"
    assert resolve_fault_description(0x01) == "设备故障 (0x01) · 请核对线控器"


def test_ascii_enriched_unknown_fault_keeps_legacy_wording() -> None:
    from faults import resolve_fault_details

    details = resolve_fault_details(0x1A, ascii_code="Z99", family="vrf")
    description = details["fault_description"] or ""
    assert "设备故障" not in description
    assert "请核对线控器" not in description
    assert "Z99" in description


def test_custom_mapping_from_key_value_and_json() -> None:
    mapping = parse_fault_mapping("0x1A=排水泵异常\n0x2B:压缩机保护")
    assert mapping[0x1A] == "排水泵异常"
    assert mapping[0x2B] == "压缩机保护"
    json_mapping = parse_fault_mapping('{"0x1A": "排水泵异常"}')
    assert json_mapping[0x1A] == "排水泵异常"
    assert resolve_fault_description(0x1A, mapping) == "排水泵异常"
    assert serialize_fault_mapping(mapping).startswith("0x1A=")
