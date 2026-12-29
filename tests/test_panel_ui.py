"""Panel frontend keeps the Scheme C control surface after the 2.1.1 redesign."""

from __future__ import annotations

from pathlib import Path

PANEL_JS = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "zhonghong_b17_lan"
    / "frontend"
    / "zhonghong-vrf-panel.js"
)


def test_panel_keeps_websocket_controls_and_refresh_guards() -> None:
    source = PANEL_JS.read_text(encoding="utf-8")
    for command in (
        "zhonghong_b17_lan/snapshot",
        "zhonghong_b17_lan/subscribe",
        "zhonghong_b17_lan/refresh",
        "zhonghong_b17_lan/rescan",
        "zhonghong_b17_lan/batch_control",
        "zhonghong_b17_lan/query_ascii_faults",
        "zhonghong_b17_lan/set_unit_type",
        "zhonghong_b17_lan/save_fault_mapping",
    ):
        assert command in source
    assert "_mappingDraftDirty" in source
    assert "_restoreUiState" in source
    assert "配置设备类型" in source
    assert "已选" in source
    assert "minmax(0," in source
    assert "室内机与水模块状态" in source
    assert "室内机与水模块状态矩阵" not in source
    assert 'data-act="batch_cool_all"' in source
    assert 'data-act="batch_cool_selected"' in source
    assert "mobile-select-all" in source
    assert "_pruneSelection" in source
    assert "_catalogScrollTop" in source
    assert "if (this._busy)" in source
    assert "connectedCallback" in source
    assert "_skipSearchCapture" in source
    assert "indeterminate" in source
    assert 'typeof snapshot !== "object"' in source
    assert "Array.isArray(this._snapshot?.units)" in source
    assert "_faultHighlightKey" in source
    assert "_units()" in source
    assert "_modeText" not in source
    assert 'this._drawerKey = ""' in source
