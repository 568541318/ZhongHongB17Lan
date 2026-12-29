"""Toshiba / ZhongHong fault-code helpers.

Unread values stay None. A numeric 0 is treated as no fault. Custom mappings
from ConfigEntry options override the built-in labels.
"""

from __future__ import annotations

import json
import re
from typing import Any

UNREAD_LABEL = None
NORMAL_LABEL = "正常"
UNKNOWN_FAULT_LABEL = "未知故障"

# Built-in labels are intentionally conservative. Toshiba OEM meanings vary by
# indoor/outdoor model, so users should confirm codes on the unit display and
# store verified mappings in the integration options.
DEFAULT_FAULT_MAP: dict[int, str] = {
    0x00: NORMAL_LABEL,
}

_HEX_RE = re.compile(r"^(?:0x)?([0-9a-fA-F]{1,2})$")


def format_error_code_hex(error_code: int | None) -> str | None:
    """Return 0xNN for a known code, or None when unread."""
    if error_code is None:
        return None
    return f"0x{int(error_code):02X}"


def has_fault(error_code: int | None) -> bool | None:
    """Return True/False for a known code, or None when unread."""
    if error_code is None:
        return None
    return int(error_code) != 0


def parse_fault_code_key(raw: Any) -> int | None:
    """Parse 26, '26', '0x1A', or '1A' into an integer code."""
    if raw is None:
        return None
    if isinstance(raw, int):
        if 0 <= raw <= 255:
            return raw
        return None
    text = str(raw).strip()
    if not text:
        return None
    match = _HEX_RE.match(text)
    if match and (
        text.lower().startswith("0x") or any(c in text.lower() for c in "abcdef")
    ):
        return int(match.group(1), 16)
    if text.isdigit():
        value = int(text, 10)
        if 0 <= value <= 255:
            return value
        return None
    if match:
        return int(match.group(1), 16)
    return None


def parse_fault_mapping(raw: Any) -> dict[int, str]:
    """Parse JSON object or key=value / key:value lines into a code map."""
    mapping: dict[int, str] = {}
    if raw is None:
        return mapping
    if isinstance(raw, dict):
        items = raw.items()
        for key, value in items:
            code = parse_fault_code_key(key)
            if code is None or value is None:
                continue
            mapping[code] = str(value).strip()
        return mapping

    text = str(raw).strip()
    if not text:
        return mapping

    if text.startswith("{"):
        try:
            loaded = json.loads(text)
        except json.JSONDecodeError:
            loaded = None
        if isinstance(loaded, dict):
            return parse_fault_mapping(loaded)

    for line in text.replace(",", "\n").splitlines():
        item = line.strip()
        if not item or item.startswith("#"):
            continue
        if "=" in item:
            key, value = item.split("=", 1)
        elif ":" in item:
            key, value = item.split(":", 1)
        else:
            continue
        code = parse_fault_code_key(key)
        label = value.strip().strip('"').strip("'")
        if code is None or not label:
            continue
        mapping[code] = label
    return mapping


def serialize_fault_mapping(mapping: dict[int, str]) -> str:
    """Serialize a mapping as stable key=value lines."""
    lines = [
        f"0x{code:02X}={label}" for code, label in sorted(mapping.items()) if label
    ]
    return "\n".join(lines)


def resolve_fault_description(
    error_code: int | None,
    custom_mapping: dict[int, str] | None = None,
    ascii_code: str | None = None,
) -> str | None:
    """Return a human label. Unread codes stay None and are never 'normal'."""
    if error_code is None and not ascii_code:
        return UNREAD_LABEL
    mapping = dict(DEFAULT_FAULT_MAP)
    if custom_mapping:
        mapping.update(custom_mapping)
    if error_code is not None:
        if error_code in mapping:
            label = mapping[error_code]
            if ascii_code and error_code != 0:
                return f"{label} ({ascii_code})"
            return label
        if error_code == 0:
            return NORMAL_LABEL
        hex_code = format_error_code_hex(error_code)
        if ascii_code:
            return f"{UNKNOWN_FAULT_LABEL} {hex_code} ({ascii_code})"
        return f"{UNKNOWN_FAULT_LABEL} {hex_code}"
    return ascii_code
