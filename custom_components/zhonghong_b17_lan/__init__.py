"""The ZhongHong B17 LAN integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er

from .const import (
    CONF_ENABLE_PANEL,
    DEFAULT_ENABLE_PANEL,
    DOMAIN,
    GATEWAY_MODEL,
    MANUFACTURER,
    PLATFORMS,
    options_require_reload,
)
from .entity_ids import migrate_kong_diao_entity_ids
from .panel import async_register_panel, async_unregister_panel
from .runtime import ZhongHongRuntime
from .websocket_api import async_register_websocket_api

_LOGGER = logging.getLogger(__name__)


def async_migrate_entry_entity_ids(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Rename existing kong_diao_* entity IDs for this config entry."""
    entity_reg = er.async_get(hass)
    entries = er.async_entries_for_config_entry(entity_reg, entry.entry_id)
    migrate_kong_diao_entity_ids(entity_reg, entries, logger=_LOGGER)


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up ZhongHong B17 LAN from a config entry."""
    hass.data.setdefault(DOMAIN, {})
    runtime = ZhongHongRuntime(hass, entry)
    try:
        await runtime.async_setup()
    except OSError as err:
        await runtime.async_shutdown()
        raise ConfigEntryNotReady(
            f"Unable to connect to ZhongHong gateway {runtime.host}:{runtime.port}"
        ) from err

    registry = dr.async_get(hass)
    gateway = registry.async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={runtime.gateway_identifier},
        manufacturer=MANUFACTURER,
        model=GATEWAY_MODEL,
        name="中弘 B17 网关",
        configuration_url=f"http://{runtime.host}",
    )
    runtime.gateway_device_id = gateway.id

    hass.data[DOMAIN][entry.entry_id] = runtime
    runtime.async_start_registry_listeners()
    entry.async_on_unload(runtime.async_stop_registry_listeners)
    async_register_websocket_api(hass)
    async_migrate_entry_entity_ids(hass, entry)

    try:
        await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
        # HA restores deleted registry rows during platform setup. Migrate again
        # so a restored kong_diao_* entity is renamed in the same session.
        async_migrate_entry_entity_ids(hass, entry)
        if entry.options.get(CONF_ENABLE_PANEL, DEFAULT_ENABLE_PANEL):
            await async_register_panel(hass)
    except Exception:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        await runtime.async_shutdown()
        raise

    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    runtime: ZhongHongRuntime | None = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    unload_ok = False
    try:
        unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    finally:
        hass.data.get(DOMAIN, {}).pop(entry.entry_id, None)
        if runtime is not None:
            await runtime.async_shutdown()

    remaining = [
        key
        for key in hass.data.get(DOMAIN, {})
        if key not in {"panel_registered", "websocket_registered"}
    ]
    if not remaining:
        async_unregister_panel(hass)
    return unload_ok


async def _async_reload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Reload only when connection, polling, or panel options change."""
    runtime: ZhongHongRuntime | None = hass.data.get(DOMAIN, {}).get(entry.entry_id)
    new_options = dict(entry.options)
    if runtime is None or options_require_reload(runtime.applied_options, new_options):
        await hass.config_entries.async_reload(entry.entry_id)
        return
    runtime.applied_options = new_options
    runtime._async_notify()
