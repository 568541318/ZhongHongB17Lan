"""The ZhongHong B17 LAN integration."""

from __future__ import annotations

import logging

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady

from .const import CONF_ENABLE_PANEL, DEFAULT_ENABLE_PANEL, DOMAIN, PLATFORMS
from .panel import async_register_panel, async_unregister_panel
from .runtime import ZhongHongRuntime
from .websocket_api import async_register_websocket_api

_LOGGER = logging.getLogger(__name__)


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

    hass.data[DOMAIN][entry.entry_id] = runtime
    async_register_websocket_api(hass)

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if entry.options.get(CONF_ENABLE_PANEL, DEFAULT_ENABLE_PANEL):
        await async_register_panel(hass)

    entry.async_on_unload(entry.add_update_listener(_async_reload_entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    runtime: ZhongHongRuntime | None = hass.data.get(DOMAIN, {}).pop(
        entry.entry_id, None
    )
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
    """Reload when options change."""
    await hass.config_entries.async_reload(entry.entry_id)
