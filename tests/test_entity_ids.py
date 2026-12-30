"""kongtiao object IDs and kong_diao_ registry migration."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace

from entity_ids import (
    migrate_kong_diao_entity_ids,
    migrated_kongtiao_entity_id,
    suggested_entity_id,
    unit_object_id,
)


class FakeRegistry:
    def __init__(self, entity_ids: list[str]) -> None:
        self.entities = {
            entity_id: SimpleNamespace(entity_id=entity_id) for entity_id in entity_ids
        }
        self.updates: list[tuple[str, str]] = []
        self.fail_on: set[str] = set()

    def async_get(self, entity_id: str):
        return self.entities.get(entity_id)

    def async_update_entity(self, entity_id: str, **kwargs):
        if entity_id in self.fail_on:
            raise ValueError("registry rejected update")
        new_entity_id = kwargs["new_entity_id"]
        entry = self.entities.pop(entity_id)
        entry.entity_id = new_entity_id
        self.entities[new_entity_id] = entry
        self.updates.append((entity_id, new_entity_id))
        return entry


def test_unit_object_id_uses_kongtiao_prefix() -> None:
    assert unit_object_id(1, 1) == "kongtiao_01_01"
    assert suggested_entity_id("climate", 1, 1) == "climate.kongtiao_01_01"
    assert (
        suggested_entity_id("sensor", 1, 2, "fault_code")
        == "sensor.kongtiao_01_02_fault_code"
    )
    assert (
        suggested_entity_id("binary_sensor", 1, 1, "fault")
        == "binary_sensor.kongtiao_01_01_fault"
    )


def test_migrated_id_rewrites_kong_diao_prefix_only() -> None:
    assert (
        migrated_kongtiao_entity_id("climate.kong_diao_01_01_indoor_unit")
        == "climate.kongtiao_01_01_indoor_unit"
    )
    assert migrated_kongtiao_entity_id("climate.living_room") is None
    assert migrated_kongtiao_entity_id("climate.kongtiao_01_01") is None


def test_migration_preserves_unique_id_and_skips_custom_ids() -> None:
    entries = [
        SimpleNamespace(
            entity_id="climate.kong_diao_01_01_indoor_unit",
            unique_id="entry_climate_1_1",
        ),
        SimpleNamespace(
            entity_id="sensor.kong_diao_01_01_fault_code",
            unique_id="entry_fault_code_1_1",
        ),
        SimpleNamespace(
            entity_id="climate.can_ting",
            unique_id="entry_climate_1_2",
        ),
    ]
    registry = FakeRegistry([entry.entity_id for entry in entries])
    migrated = migrate_kong_diao_entity_ids(registry, entries)
    assert migrated == [
        (
            "climate.kong_diao_01_01_indoor_unit",
            "climate.kongtiao_01_01_indoor_unit",
        ),
        (
            "sensor.kong_diao_01_01_fault_code",
            "sensor.kongtiao_01_01_fault_code",
        ),
    ]
    assert entries[0].unique_id == "entry_climate_1_1"
    assert entries[1].unique_id == "entry_fault_code_1_1"
    assert entries[2].entity_id == "climate.can_ting"
    assert registry.async_get("climate.can_ting") is not None


def test_migration_skips_collisions_and_value_errors() -> None:
    entries = [
        SimpleNamespace(
            entity_id="climate.kong_diao_01_01_indoor_unit",
            unique_id="entry_climate_1_1",
        ),
        SimpleNamespace(
            entity_id="binary_sensor.kong_diao_01_02_fault",
            unique_id="entry_fault_1_2",
        ),
    ]
    registry = FakeRegistry(
        [
            "climate.kong_diao_01_01_indoor_unit",
            "climate.kongtiao_01_01_indoor_unit",
            "binary_sensor.kong_diao_01_02_fault",
        ]
    )
    registry.fail_on.add("binary_sensor.kong_diao_01_02_fault")
    migrated = migrate_kong_diao_entity_ids(registry, entries)
    assert migrated == []
    assert registry.async_get("climate.kong_diao_01_01_indoor_unit") is not None
    assert registry.async_get("binary_sensor.kong_diao_01_02_fault") is not None
    assert entries[0].unique_id == "entry_climate_1_1"
    assert entries[1].unique_id == "entry_fault_1_2"


def test_migration_is_idempotent() -> None:
    entries = [
        SimpleNamespace(
            entity_id="climate.kong_diao_01_01_indoor_unit",
            unique_id="entry_climate_1_1",
        )
    ]
    registry = FakeRegistry([entries[0].entity_id])
    first = migrate_kong_diao_entity_ids(registry, entries)
    assert first == [
        (
            "climate.kong_diao_01_01_indoor_unit",
            "climate.kongtiao_01_01_indoor_unit",
        )
    ]
    entries[0].entity_id = "climate.kongtiao_01_01_indoor_unit"
    second = migrate_kong_diao_entity_ids(registry, entries)
    assert second == []
    assert entries[0].unique_id == "entry_climate_1_1"
    assert registry.async_get("climate.kongtiao_01_01_indoor_unit") is not None
    assert registry.async_get("climate.kong_diao_01_01_indoor_unit") is None


def test_post_setup_migration_renames_restored_deleted_entity() -> None:
    live_entries: list[SimpleNamespace] = []
    registry = FakeRegistry([])

    # First pass runs before platforms load, so a deleted entity is absent.
    assert migrate_kong_diao_entity_ids(registry, live_entries) == []

    restored = SimpleNamespace(
        entity_id="climate.kong_diao_01_01_indoor_unit",
        unique_id="entry_climate_1_1",
    )
    live_entries.append(restored)
    registry.entities[restored.entity_id] = restored

    migrated = migrate_kong_diao_entity_ids(registry, live_entries)
    assert migrated == [
        (
            "climate.kong_diao_01_01_indoor_unit",
            "climate.kongtiao_01_01_indoor_unit",
        )
    ]
    assert restored.unique_id == "entry_climate_1_1"
    assert restored.entity_id == "climate.kongtiao_01_01_indoor_unit"


def test_setup_entry_migrates_before_and_after_platform_setup() -> None:
    source = (
        Path(__file__).resolve().parents[1]
        / "custom_components"
        / "zhonghong_b17_lan"
        / "__init__.py"
    ).read_text(encoding="utf-8")
    first = source.find("async_migrate_entry_entity_ids(hass, entry)")
    setup = source.find("async_forward_entry_setups(entry, PLATFORMS)")
    second = source.find("async_migrate_entry_entity_ids(hass, entry)", first + 1)
    assert first != -1
    assert setup != -1
    assert second != -1
    assert first < setup < second
