"""Constants for the ZhongHong B17 LAN integration."""

from __future__ import annotations

import json
from pathlib import Path

DOMAIN = "zhonghong_b17_lan"
MANUFACTURER = "ZhongHong"
GATEWAY_MODEL = "B17"
INDOOR_MODEL = "Toshiba VRF Indoor"

CONF_GATEWAY_ADDRESS = "gateway_address"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_ENABLE_ASCII_FAULT_QUERY = "enable_ascii_fault_query"
CONF_FAULT_MAPPING = "fault_mapping"
CONF_ENABLE_PANEL = "enable_panel"
CONF_UNIT_TYPES = "unit_types"
CONF_HYDRO_MIN_TEMP = "hydro_min_temp"
CONF_HYDRO_MAX_TEMP = "hydro_max_temp"

DEFAULT_PORT = 9999
DEFAULT_GATEWAY_ADDRESS = 1
DEFAULT_SCAN_INTERVAL = 60
DEFAULT_ENABLE_ASCII_FAULT_QUERY = False
DEFAULT_ENABLE_PANEL = True
DEFAULT_HYDRO_MIN_TEMP = 20
DEFAULT_HYDRO_MAX_TEMP = 55

ASCII_FAULT_QUERY_TIMEOUT = 3.0
ASCII_FAULT_NO_REPLY_MESSAGE = "网关未返回 ASCII 故障码（可能当前固件不支持 0x50 0x04）"
ASCII_FAULT_REPLY_MESSAGE = "已更新东芝 ASCII 故障码"

PLATFORMS = ["climate", "binary_sensor", "sensor", "button"]

PANEL_URL_PATH = "zhonghong-vrf"
PANEL_TITLE = "东芝空调管理"
PANEL_ICON = "mdi:air-conditioner"
PANEL_JS_PATH = "/zhonghong_b17_lan/zhonghong-vrf-panel.js"
PANEL_ELEMENT = "zhonghong-vrf-panel"
GATEWAY_OFFLINE_MESSAGE = "网关离线，指令未发送"


def load_manifest_version() -> str:
    """Return the integration version from manifest.json."""
    manifest_path = Path(__file__).with_name("manifest.json")
    payload = json.loads(manifest_path.read_text(encoding="utf-8"))
    return str(payload["version"])


def versioned_panel_js_url(version: str | None = None) -> str:
    """Return the panel module URL with a cache-busting version query."""
    return f"{PANEL_JS_PATH}?v={version or load_manifest_version()}"


def gateway_command_error(connected: bool, sent: bool) -> str | None:
    """Return a user-facing error when a control command was not sent."""
    if not connected or not sent:
        return GATEWAY_OFFLINE_MESSAGE
    return None


SIGNAL_UNITS_CHANGED = f"{DOMAIN}_units_changed"

RELOAD_OPTION_KEYS = (
    CONF_SCAN_INTERVAL,
    CONF_ENABLE_ASCII_FAULT_QUERY,
    CONF_ENABLE_PANEL,
)


def options_require_reload(old: dict, new: dict) -> bool:
    """Return True when option changes need a full config-entry reload."""
    return any(old.get(key) != new.get(key) for key in RELOAD_OPTION_KEYS)
