"""Split Toshiba fault knowledge base and enrichment tests."""

from __future__ import annotations

from faults import resolve_fault_description, resolve_fault_details
from toshiba_fault_codes import lookup_fault, search_faults


def test_a01_on_hydro_includes_self_check() -> None:
    entry = lookup_fault("A01", "hydro")
    assert entry is not None
    assert entry["name"] == "水泵或水流量不足"
    assert "补水" in entry["fix"]
    assert "Y 型滤网" in entry["fix"]
    details = resolve_fault_details(0x01, ascii_code="A01", family="hydro")
    assert details["fault_meaning"] == "水泵或水流量不足"
    assert details["fault_action"] == "self"
    assert "A01" in (details["fault_description"] or "")


def test_f10_differs_between_hydro_and_vrf() -> None:
    hydro = lookup_fault("F10", "hydro")
    vrf = lookup_fault("F10", "vrf")
    assert hydro is not None and vrf is not None
    assert "TWI" in hydro["name"]
    assert "TA" in vrf["name"]
    assert hydro["name"] != vrf["name"]


def test_split_codes_differ_and_are_case_insensitive() -> None:
    for code in ("F11", "L07", "L09"):
        hydro = lookup_fault(f" {code.lower()} ", "hydro")
        vrf = lookup_fault(code.lower(), "vrf")
        assert hydro is not None and vrf is not None
        assert hydro["name"] != vrf["name"]
    hydro_f14 = lookup_fault("f14", "hydro")
    assert hydro_f14 is not None
    assert "TTW" in hydro_f14["name"]
    assert lookup_fault("F14", "vrf") is None


def test_p10_and_e04_on_vrf() -> None:
    p10 = resolve_fault_details(None, ascii_code="P10", family="vrf")
    e04 = resolve_fault_details(None, ascii_code="E04", family="vrf")
    assert p10["fault_meaning"] == "室内机排水溢出"
    assert p10["fault_action"] == "self"
    assert e04["fault_meaning"] == "室内外通信故障（室内机侧检测）"


def test_ff_is_gateway_comm_loss() -> None:
    details = resolve_fault_details(0xFF, family="vrf")
    assert details["fault_meaning"] == "网关与空调通信超时/失联"
    assert "通信失联" in (details["fault_description"] or "")
    assert "15 分钟" in (details["fault_description"] or "")
    assert details["fault_code_ascii"] is None
    assert resolve_fault_description(0xFF) == details["fault_description"]
    from faults import has_fault

    assert has_fault(0xFF) is True


def test_unknown_code_stays_unknown_and_does_not_guess_letter() -> None:
    details = resolve_fault_details(0x1A, family="hydro")
    assert details["fault_description"] == "设备故障 (0x1A) · 请核对线控器"
    assert details["fault_code_ascii"] is None
    assert lookup_fault("ZZ9", "hydro") is None
    assert lookup_fault("A01", "vrf") is None


def test_custom_mapping_with_letter_code_is_enriched() -> None:
    mapping = {0x01: "A01 水流故障"}
    details = resolve_fault_details(0x01, mapping, family="hydro")
    assert details["fault_code_ascii"] == "A01"
    assert details["fault_meaning"] == "水泵或水流量不足"
    assert details["fault_cause"]


def test_search_filters_by_keyword_and_family() -> None:
    hits = search_faults("排水", "vrf")
    assert any(item["code"] == "P10" for item in hits)
    hydro_hits = search_faults("水流量", "hydro")
    assert hydro_hits[0]["code"] == "A01"
