"""Display-name priority and registry listener refresh tests."""

from __future__ import annotations

from types import SimpleNamespace

from names import (
    REGISTRY_EVENTS,
    fallback_unit_name,
    pick_display_name,
    registry_event_is_relevant,
    resolve_unit_identity,
    subscribe_registry_updates,
)


def test_fallback_name_keeps_legacy_label() -> None:
    assert fallback_unit_name(1, 1) == "空调 01-01"


def test_display_name_priority_chain() -> None:
    fallback = "空调 01-01"
    assert (
        pick_display_name(
            fallback=fallback,
            device_name_by_user="餐厅空调",
            entity_name="客厅空调",
            entity_customized=True,
            device_name="空调 01-01",
        )
        == "餐厅空调"
    )
    assert (
        pick_display_name(
            fallback=fallback,
            entity_name="餐厅空调",
            entity_original_name="室内机",
            entity_customized=True,
            device_name="空调 01-01",
        )
        == "餐厅空调"
    )
    assert (
        pick_display_name(
            fallback=fallback,
            entity_name=None,
            entity_original_name="室内机",
            entity_customized=True,
            device_name="空调 01-01",
        )
        == "室内机"
    )
    assert (
        pick_display_name(
            fallback=fallback,
            entity_original_name="室内机",
            entity_customized=False,
            device_name="空调 01-01",
        )
        == "空调 01-01"
    )
    assert pick_display_name(fallback=fallback) == fallback


def test_resolve_unit_identity_includes_area_and_device_id() -> None:
    device = SimpleNamespace(
        name_by_user="餐厅空调",
        name="空调 01-01",
        area_id="living",
        id="dev-1",
    )
    climate = SimpleNamespace(
        name=None,
        original_name="室内机",
        area_id=None,
        entity_id="climate.kongtiao_01_01",
    )
    area = SimpleNamespace(name="客厅")
    identity = resolve_unit_identity(
        addr_out=1,
        addr_in=1,
        device=device,
        climate_entity=climate,
        area=area,
    )
    assert identity["name"] == "空调 01-01"
    assert identity["display_name"] == "餐厅空调"
    assert identity["area_id"] == "living"
    assert identity["area_name"] == "客厅"
    assert identity["device_id"] == "dev-1"
    assert identity["entity_id"] == "climate.kongtiao_01_01"


def test_resolve_unit_identity_entity_id_missing() -> None:
    identity = resolve_unit_identity(addr_out=1, addr_in=1)
    assert identity["entity_id"] is None


def test_entity_area_overrides_device_area() -> None:
    device = SimpleNamespace(
        name_by_user=None,
        name="空调 01-01",
        area_id="living",
        id="dev-1",
    )
    climate = SimpleNamespace(name=None, original_name="室内机", area_id="dining")
    area = SimpleNamespace(name="餐厅")
    identity = resolve_unit_identity(
        addr_out=1,
        addr_in=1,
        device=device,
        climate_entity=climate,
        area=area,
    )
    assert identity["area_id"] == "dining"
    assert identity["area_name"] == "餐厅"


def test_registry_events_ignore_unrelated_devices() -> None:
    watch = {
        "device_ids": {"dev-1"},
        "entity_ids": {"climate.can_ting"},
        "area_ids": {"living"},
        "config_entry_id": "entry-1",
    }
    assert registry_event_is_relevant(
        "device_registry_updated", {"device_id": "dev-1"}, **watch
    )
    assert not registry_event_is_relevant(
        "device_registry_updated", {"device_id": "other"}, **watch
    )
    assert registry_event_is_relevant(
        "entity_registry_updated", {"entity_id": "climate.can_ting"}, **watch
    )
    assert not registry_event_is_relevant(
        "entity_registry_updated", {"entity_id": "light.kitchen"}, **watch
    )
    assert registry_event_is_relevant(
        "area_registry_updated", {"area_id": "living"}, **watch
    )
    assert not registry_event_is_relevant(
        "area_registry_updated", {"area_id": "garage"}, **watch
    )


def test_registry_listener_refresh_and_cleanup() -> None:
    handlers: dict[str, object] = {}
    notified: list[str] = []

    def listen(event_type, handler):
        handlers[event_type] = handler

        def _unsub() -> None:
            handlers.pop(event_type, None)

        return _unsub

    unsubscribe = subscribe_registry_updates(
        listen, lambda event: notified.append(str(event))
    )
    assert set(handlers) == set(REGISTRY_EVENTS)
    handlers["device_registry_updated"]("renamed")
    handlers["area_registry_updated"]("moved")
    assert notified == ["renamed", "moved"]
    unsubscribe()
    assert handlers == {}
