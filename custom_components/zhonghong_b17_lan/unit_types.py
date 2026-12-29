"""Per-unit indoor vs hydro classification and temperature ranges."""

from __future__ import annotations

from typing import Any

UNIT_TYPE_AUTO = "auto"
UNIT_TYPE_INDOOR = "indoor"
UNIT_TYPE_HYDRO = "hydro"
VALID_UNIT_TYPES = (UNIT_TYPE_AUTO, UNIT_TYPE_INDOOR, UNIT_TYPE_HYDRO)

INDOOR_MIN_TEMP = 16.0
INDOOR_MAX_TEMP = 30.0
DEFAULT_HYDRO_MIN_TEMP = 20.0
DEFAULT_HYDRO_MAX_TEMP = 55.0
HYDRO_AUTO_DETECT_THRESHOLD = 30.0

UNIT_TYPE_LABELS = {
    UNIT_TYPE_AUTO: "自动",
    UNIT_TYPE_INDOOR: "空调内机",
    UNIT_TYPE_HYDRO: "地暖水模块",
}


def unit_address_key(addr_out: int, addr_in: int) -> str:
    """Return a stable 01-02 style key for options storage."""
    return f"{int(addr_out):02d}-{int(addr_in):02d}"


def normalize_unit_type(raw: Any) -> str:
    """Return auto/indoor/hydro, defaulting unknown values to auto."""
    text = str(raw or UNIT_TYPE_AUTO).strip().lower()
    aliases = {
        "auto": UNIT_TYPE_AUTO,
        "automatic": UNIT_TYPE_AUTO,
        "indoor": UNIT_TYPE_INDOOR,
        "vrf": UNIT_TYPE_INDOOR,
        "ac": UNIT_TYPE_INDOOR,
        "hydro": UNIT_TYPE_HYDRO,
        "floor": UNIT_TYPE_HYDRO,
        "water": UNIT_TYPE_HYDRO,
    }
    return aliases.get(text, UNIT_TYPE_AUTO)


def parse_unit_types(raw: Any) -> dict[str, str]:
    """Parse a dict or address=type lines into a unit-type map."""
    parsed: dict[str, str] = {}
    if raw is None:
        return parsed
    if isinstance(raw, dict):
        for key, value in raw.items():
            address = _normalize_address_key(key)
            if address:
                parsed[address] = normalize_unit_type(value)
        return parsed

    text = str(raw).strip()
    if not text:
        return parsed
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
        address = _normalize_address_key(key)
        if address:
            parsed[address] = normalize_unit_type(value)
    return parsed


def serialize_unit_types(mapping: dict[str, str]) -> dict[str, str]:
    """Return a stable dict suitable for ConfigEntry options."""
    return {
        address: normalize_unit_type(kind)
        for address, kind in sorted(mapping.items())
        if address
    }


def serialize_unit_types_text(mapping: dict[str, str]) -> str:
    """Return address=type lines for the Options Flow text field."""
    return "\n".join(
        f"{address}={kind}" for address, kind in serialize_unit_types(mapping).items()
    )


def _normalize_address_key(raw: Any) -> str | None:
    text = str(raw or "").strip().replace("_", "-")
    if not text:
        return None
    parts = text.split("-")
    if len(parts) != 2:
        return None
    try:
        addr_out = int(parts[0], 10)
        addr_in = int(parts[1], 10)
    except ValueError:
        return None
    if not (0 <= addr_out <= 255 and 0 <= addr_in <= 255):
        return None
    return unit_address_key(addr_out, addr_in)


def configured_unit_type(
    mapping: dict[str, str] | None, addr_out: int, addr_in: int
) -> str:
    """Return the stored type for one unit, defaulting to auto."""
    if not mapping:
        return UNIT_TYPE_AUTO
    return normalize_unit_type(mapping.get(unit_address_key(addr_out, addr_in)))


def detect_hydro_from_target(target_temperature: Any) -> bool:
    """Auto mode treats a target above 30°C as a hydro / floor-heating module."""
    if target_temperature is None:
        return False
    try:
        return float(target_temperature) > HYDRO_AUTO_DETECT_THRESHOLD
    except (TypeError, ValueError):
        return False


def resolve_unit_kind(
    configured: str,
    target_temperature: Any = None,
    previously_detected_hydro: bool = False,
) -> tuple[str, bool]:
    """Return (resolved indoor|hydro, sticky auto-detect flag)."""
    kind = normalize_unit_type(configured)
    if kind == UNIT_TYPE_HYDRO:
        return UNIT_TYPE_HYDRO, previously_detected_hydro
    if kind == UNIT_TYPE_INDOOR:
        return UNIT_TYPE_INDOOR, previously_detected_hydro
    detected = previously_detected_hydro or detect_hydro_from_target(target_temperature)
    if detected:
        return UNIT_TYPE_HYDRO, True
    return UNIT_TYPE_INDOOR, False


def temperature_range(
    kind: str,
    hydro_min: float = DEFAULT_HYDRO_MIN_TEMP,
    hydro_max: float = DEFAULT_HYDRO_MAX_TEMP,
) -> tuple[float, float]:
    """Return the climate min/max for a resolved unit kind."""
    if normalize_unit_type(kind) == UNIT_TYPE_HYDRO or kind == UNIT_TYPE_HYDRO:
        low = float(hydro_min)
        high = float(hydro_max)
        if high < low:
            low, high = high, low
        return low, high
    return INDOOR_MIN_TEMP, INDOOR_MAX_TEMP


def should_skip_hydro_batch_cool(
    *,
    is_hydro: bool,
    explicitly_selected: bool,
    skip_hydro: bool = True,
) -> bool:
    """Skip hydro units on batch cool unless the user explicitly selected them."""
    if not is_hydro:
        return False
    if explicitly_selected:
        return False
    return bool(skip_hydro)


def fault_family_for_kind(kind: str) -> str:
    """Map a resolved unit kind onto the Toshiba fault-table family."""
    if kind == UNIT_TYPE_HYDRO:
        return "hydro"
    return "vrf"
