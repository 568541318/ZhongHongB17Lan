"""Options reload policy tests."""

from __future__ import annotations

from const import options_require_reload


def test_fault_mapping_only_change_does_not_reload() -> None:
    old = {
        "scan_interval": 60,
        "enable_ascii_fault_query": False,
        "enable_panel": True,
        "fault_mapping": "",
    }
    new = dict(old)
    new["fault_mapping"] = "0x1A=排水泵异常"
    new["unit_types"] = {"01-02": "hydro"}
    new["hydro_min_temp"] = 20
    new["hydro_max_temp"] = 55
    assert options_require_reload(old, new) is False


def test_polling_or_panel_change_requires_reload() -> None:
    old = {
        "scan_interval": 60,
        "enable_ascii_fault_query": False,
        "enable_panel": True,
        "fault_mapping": "",
    }
    polling = dict(old)
    polling["scan_interval"] = 0
    panel = dict(old)
    panel["enable_panel"] = False
    assert options_require_reload(old, polling) is True
    assert options_require_reload(old, panel) is True
