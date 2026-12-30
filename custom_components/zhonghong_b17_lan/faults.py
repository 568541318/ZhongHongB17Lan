"""Toshiba / ZhongHong fault-code helpers.

Unread values stay None. A numeric 0 is treated as no fault. Custom mappings
from ConfigEntry options override the built-in labels. Letter codes from the
optional 0x50/0x04 ASCII query, or from a user mapping label, are enriched
from the split Toshiba knowledge base. Raw Byte.11 values are never guessed
into Toshiba letter codes.
"""

from __future__ import annotations

import json
import re
from typing import Any

try:
    from .toshiba_fault_codes import (
        COMM_LOSS_CAUSE,
        COMM_LOSS_CODE,
        COMM_LOSS_DESCRIPTION,
        COMM_LOSS_FIX,
        COMM_LOSS_MEANING,
        extract_fault_code,
        lookup_fault,
    )
except ImportError:  # pragma: no cover - standalone test imports
    from toshiba_fault_codes import (
        COMM_LOSS_CAUSE,
        COMM_LOSS_CODE,
        COMM_LOSS_DESCRIPTION,
        COMM_LOSS_FIX,
        COMM_LOSS_MEANING,
        extract_fault_code,
        lookup_fault,
    )

UNREAD_LABEL = None
NORMAL_LABEL = "正常"
UNKNOWN_FAULT_LABEL = "未知故障"
UNMAPPED_FAULT_HINT = "请核对线控器"


def unmapped_fault_label(error_code: int) -> str:
    """Return the default label for an unmapped non-zero single-byte code."""
    hex_code = format_error_code_hex(error_code)
    return f"设备故障 ({hex_code}) · {UNMAPPED_FAULT_HINT}"


# Built-in labels are intentionally conservative. Toshiba OEM meanings vary by
# indoor/outdoor model, so users should confirm codes on the unit display and
# store verified mappings in the integration options.
DEFAULT_FAULT_MAP: dict[int, str] = {
    0x00: NORMAL_LABEL,
    COMM_LOSS_CODE: COMM_LOSS_DESCRIPTION,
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


def _empty_details() -> dict[str, Any]:
    return {
        "fault_description": UNREAD_LABEL,
        "fault_meaning": None,
        "fault_cause": None,
        "fault_action": None,
        "fault_fix": None,
        "fault_code_ascii": None,
        "fault_family": None,
        "fault_action_label": None,
    }


def _apply_knowledge(
    details: dict[str, Any], letter_code: str | None, family: str | None
) -> dict[str, Any]:
    if not letter_code:
        return details
    details["fault_code_ascii"] = letter_code
    entry = lookup_fault(letter_code, family)
    if entry is None:
        if not details.get("fault_meaning"):
            details["fault_meaning"] = letter_code
        return details
    details["fault_meaning"] = entry["name"]
    details["fault_cause"] = entry["cause"]
    details["fault_action"] = entry["action"]
    details["fault_fix"] = entry["fix"]
    details["fault_family"] = entry["family"]
    details["fault_action_label"] = entry["action_label"]
    return details


def resolve_fault_details(
    error_code: int | None,
    custom_mapping: dict[int, str] | None = None,
    ascii_code: str | None = None,
    family: str | None = None,
) -> dict[str, Any]:
    """Return structured fault fields for snapshots, entities, and the panel."""
    details = _empty_details()
    details["fault_family"] = family
    ascii_letter = extract_fault_code(ascii_code)
    mapping_letter = None

    if error_code is None and not ascii_letter:
        return details

    mapping = dict(DEFAULT_FAULT_MAP)
    if custom_mapping:
        mapping.update(custom_mapping)

    if error_code is not None:
        code = int(error_code)
        if code == COMM_LOSS_CODE:
            details["fault_description"] = COMM_LOSS_DESCRIPTION
            details["fault_meaning"] = COMM_LOSS_MEANING
            details["fault_cause"] = COMM_LOSS_CAUSE
            details["fault_action"] = "self"
            details["fault_fix"] = COMM_LOSS_FIX
            details["fault_action_label"] = "用户可自查"
            if ascii_letter:
                details["fault_description"] = (
                    f"{COMM_LOSS_DESCRIPTION} ({ascii_letter})"
                )
                _apply_knowledge(details, ascii_letter, family)
            return details
        if code in mapping:
            label = mapping[code]
            mapping_letter = extract_fault_code(label)
            if ascii_letter and code != 0:
                details["fault_description"] = f"{label} ({ascii_letter})"
            else:
                details["fault_description"] = label
            if code == 0 and not ascii_letter:
                details["fault_meaning"] = NORMAL_LABEL
                return details
        elif code == 0:
            details["fault_description"] = NORMAL_LABEL
            details["fault_meaning"] = NORMAL_LABEL
            if not ascii_letter:
                return details
        else:
            hex_code = format_error_code_hex(code)
            if ascii_letter:
                details["fault_description"] = (
                    f"{UNKNOWN_FAULT_LABEL} {hex_code} ({ascii_letter})"
                )
            else:
                label = unmapped_fault_label(code)
                details["fault_description"] = label
                details["fault_meaning"] = label
                return details
    elif ascii_letter:
        details["fault_description"] = ascii_letter

    letter = ascii_letter or mapping_letter
    if letter:
        _apply_knowledge(details, letter, family)
        meaning = details.get("fault_meaning")
        if meaning and letter and details.get("fault_description"):
            description = str(details["fault_description"])
            if meaning not in description:
                details["fault_description"] = f"{letter} {meaning}"
        elif meaning and not details.get("fault_description"):
            details["fault_description"] = f"{letter} {meaning}"
    return details


def resolve_fault_description(
    error_code: int | None,
    custom_mapping: dict[int, str] | None = None,
    ascii_code: str | None = None,
    family: str | None = None,
) -> str | None:
    """Return a human label. Unread codes stay None and are never 'normal'."""
    return resolve_fault_details(error_code, custom_mapping, ascii_code, family).get(
        "fault_description"
    )
