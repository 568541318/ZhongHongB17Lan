"""Display-name priority and registry listener refresh tests."""

from __future__ import annotations

from types import SimpleNamespace

from names import (
    REGISTRY_EVENTS,
    fallback_unit_name,
    pick_display_name,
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
    climate = SimpleNamespace(name=None, original_name="室内机", area_id=None)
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
