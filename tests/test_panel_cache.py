"""Panel cache-busting URL tests."""

from __future__ import annotations

import json
from pathlib import Path

from const import PANEL_JS_PATH, load_manifest_version, versioned_panel_js_url

MANIFEST = (
    Path(__file__).resolve().parents[1]
    / "custom_components"
    / "zhonghong_b17_lan"
    / "manifest.json"
)


def test_versioned_panel_url_matches_manifest() -> None:
    version = json.loads(MANIFEST.read_text(encoding="utf-8"))["version"]
    assert load_manifest_version() == version
    url = versioned_panel_js_url()
    assert url == f"{PANEL_JS_PATH}?v={version}"
    assert url.endswith(f"?v={version}")
    assert versioned_panel_js_url("2.1.0") == f"{PANEL_JS_PATH}?v=2.1.0"
