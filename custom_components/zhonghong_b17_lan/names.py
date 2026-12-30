"""Display-name and area resolution for indoor units.

Home Assistant registry objects are optional so unit tests can exercise the
priority chain without importing Home Assistant.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

REGISTRY_EVENTS = (
    "device_registry_updated",
    "entity_registry_updated",
    "area_registry_updated",
)


def fallback_unit_name(addr_out: int, addr_in: int) -> str:
    """Return the legacy snapshot name that older callers still expect."""
    return f"空调 {addr_out:02d}-{addr_in:02d}"


def _clean(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value).strip()
    return text or None


def pick_display_name(
    *,
    fallback: str,
    device_name_by_user: str | None = None,
    entity_name: str | None = None,
    entity_original_name: str | None = None,
    entity_customized: bool = False,
    device_name: str | None = None,
) -> str:
    """Resolve the panel display name using the v2.1.0 priority chain."""
    custom_device = _clean(device_name_by_user)
    if custom_device:
        return custom_device
    if entity_customized or _clean(entity_name):
        custom_entity = _clean(entity_name) or _clean(entity_original_name)
        if custom_entity:
            return custom_entity
    original_device = _clean(device_name)
    if original_device:
        return original_device
    return fallback


def resolve_unit_identity(
    *,
    addr_out: int,
    addr_in: int,
    device: Any = None,
    climate_entity: Any = None,
    area: Any = None,
) -> dict[str, Any]:
    """Build display_name / area / device_id fields from registry-like objects."""
    fallback = fallback_unit_name(addr_out, addr_in)
    entity_name = getattr(climate_entity, "name", None) if climate_entity else None
    entity_original = (
        getattr(climate_entity, "original_name", None) if climate_entity else None
    )
    display_name = pick_display_name(
        fallback=fallback,
        device_name_by_user=getattr(device, "name_by_user", None) if device else None,
        entity_name=entity_name,
        entity_original_name=entity_original,
        entity_customized=climate_entity is not None and entity_name is not None,
        device_name=getattr(device, "name", None) if device else None,
    )
    # HA entity area_id overrides the parent device area when set.
    area_id = None
    if climate_entity is not None:
        area_id = getattr(climate_entity, "area_id", None)
    if not area_id and device is not None:
        area_id = getattr(device, "area_id", None)
    area_name = getattr(area, "name", None) if area is not None else None
    device_id = getattr(device, "id", None) if device is not None else None
    return {
        "name": fallback,
        "display_name": display_name,
        "area_id": area_id,
        "area_name": _clean(area_name),
        "device_id": device_id,
        "entity_id": getattr(climate_entity, "entity_id", None),
    }


def registry_event_is_relevant(
    event_type: str,
    event_data: dict[str, Any] | None,
    *,
    device_ids: set[str],
    entity_ids: set[str],
    area_ids: set[str],
    config_entry_id: str | None = None,
) -> bool:
    """Return True when a registry event can change this integration's labels."""
    data = event_data or {}
    if event_type == "device_registry_updated":
        device_id = data.get("device_id")
        return bool(device_id and device_id in device_ids)
    if event_type == "entity_registry_updated":
        entity_id = data.get("entity_id") or data.get("old_entity_id")
        if entity_id and entity_id in entity_ids:
            return True
        return bool(config_entry_id and data.get("config_entry_id") == config_entry_id)
    if event_type == "area_registry_updated":
        area_id = data.get("area_id")
        return bool(area_id and area_id in area_ids)
    return False


def subscribe_registry_updates(
    listen: Callable[[str, Callable[..., Any]], Callable[[], None]],
    on_update: Callable[..., Any],
) -> Callable[[], None]:
    """Listen for device/entity/area registry changes and return an unsubscriber."""
    unsubscribers = [listen(event_type, on_update) for event_type in REGISTRY_EVENTS]

    def _unsubscribe() -> None:
        for unsub in unsubscribers:
            unsub()

    return _unsubscribe
