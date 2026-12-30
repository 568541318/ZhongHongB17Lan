"""Stable object IDs and kong_diao_ → kongtiao_ entity-id migration.

Home Assistant Core 2026.12 does not expose ``_attr_suggested_object_id``.
``Entity.suggested_object_id`` returns the entity name and is stored as
``object_id_base``, which is prefixed with the device name when
``has_entity_name`` is True. Device name ``空调 01-01`` therefore slugifies to
``kong_diao_01_01``. Assigning ``entity.entity_id`` before the entity is added
stores an unprefixed ``suggested_object_id``, which is how new entities receive
``climate.kongtiao_01_01``.
"""

from __future__ import annotations

import logging
from collections.abc import Iterable
from typing import Any, Protocol

KONG_DIAO_PREFIX = "kong_diao_"
KONGTIAO_PREFIX = "kongtiao_"


class _RegistryEntry(Protocol):
    entity_id: str
    unique_id: str


class _EntityRegistry(Protocol):
    def async_get(self, entity_id: str) -> Any: ...

    def async_update_entity(self, entity_id: str, **kwargs: Any) -> Any: ...


def unit_object_id(addr_out: int, addr_in: int, suffix: str | None = None) -> str:
    """Return the pinyin object id for one indoor unit or companion entity."""
    base = f"{KONGTIAO_PREFIX}{int(addr_out):02d}_{int(addr_in):02d}"
    if suffix:
        return f"{base}_{suffix}"
    return base


def suggested_entity_id(
    domain: str, addr_out: int, addr_in: int, suffix: str | None = None
) -> str:
    """Return ``domain.kongtiao_XX_YY`` or ``domain.kongtiao_XX_YY_suffix``."""
    return f"{domain}.{unit_object_id(addr_out, addr_in, suffix)}"


def migrated_kongtiao_entity_id(entity_id: str) -> str | None:
    """Return the kongtiao_ replacement for a kong_diao_ entity id, else None."""
    if "." not in entity_id:
        return None
    domain, object_id = entity_id.split(".", 1)
    if not object_id.startswith(KONG_DIAO_PREFIX):
        return None
    return f"{domain}.{KONGTIAO_PREFIX}{object_id.removeprefix(KONG_DIAO_PREFIX)}"


def migrate_kong_diao_entity_ids(
    entity_reg: _EntityRegistry,
    entries: Iterable[_RegistryEntry],
    *,
    logger: logging.Logger | None = None,
) -> list[tuple[str, str]]:
    """Rename kong_diao_* registry entries to kongtiao_* without touching unique_id.

    User-customized entity IDs that do not start with ``kong_diao_`` are left
    alone. Collisions and ``ValueError`` from the registry are skipped with a
    warning so setup can continue.
    """
    log = logger or logging.getLogger(__name__)
    migrated: list[tuple[str, str]] = []
    for entry_item in entries:
        entity_id = entry_item.entity_id
        new_entity_id = migrated_kongtiao_entity_id(entity_id)
        if new_entity_id is None:
            continue
        unique_id = getattr(entry_item, "unique_id", None)
        if entity_reg.async_get(new_entity_id) is not None:
            log.warning(
                "Skip entity id migration %s -> %s: target already exists (unique_id=%s)",
                entity_id,
                new_entity_id,
                unique_id,
            )
            continue
        try:
            entity_reg.async_update_entity(entity_id, new_entity_id=new_entity_id)
        except ValueError as err:
            log.warning(
                "Skip entity id migration %s -> %s: %s (unique_id=%s)",
                entity_id,
                new_entity_id,
                err,
                unique_id,
            )
            continue
        migrated.append((entity_id, new_entity_id))
        log.info(
            "Migrated entity id %s -> %s (unique_id=%s)",
            entity_id,
            new_entity_id,
            unique_id,
        )
    return migrated
