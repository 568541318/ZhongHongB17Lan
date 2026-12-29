"""Gateway buttons for refresh and rediscovery."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .entity import ZhongHongGatewayEntity
from .runtime import ZhongHongRuntime


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    runtime: ZhongHongRuntime = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        [
            ZhongHongRefreshButton(runtime),
            ZhongHongRescanButton(runtime),
        ]
    )


class ZhongHongRefreshButton(ZhongHongGatewayEntity, ButtonEntity):
    """Query all indoor unit status immediately."""

    _attr_translation_key = "refresh_status"
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, runtime: ZhongHongRuntime) -> None:
        super().__init__(runtime)
        self._attr_unique_id = f"{runtime.entry.entry_id}_refresh_status"

    async def async_press(self) -> None:
        await self.runtime.async_refresh()


class ZhongHongRescanButton(ZhongHongGatewayEntity, ButtonEntity):
    """Rediscover indoor units on the VRF bus."""

    _attr_translation_key = "rescan_devices"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, runtime: ZhongHongRuntime) -> None:
        super().__init__(runtime)
        self._attr_unique_id = f"{runtime.entry.entry_id}_rescan_devices"

    async def async_press(self) -> None:
        await self.runtime.async_rescan()
