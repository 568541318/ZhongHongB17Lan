"""Shared entity helpers."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity import Entity

from .const import GATEWAY_MODEL, INDOOR_MODEL, MANUFACTURER
from .runtime import ZhongHongRuntime
from .zhong_hong_b17_hvac.hvac import HVAC as ZhongHongHVAC


class ZhongHongGatewayEntity(Entity):
    """Base entity attached to the B17 gateway device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: ZhongHongRuntime) -> None:
        self.runtime = runtime
        self._attr_device_info = DeviceInfo(
            identifiers={runtime.gateway_identifier},
            name="中弘 B17 网关",
            manufacturer=MANUFACTURER,
            model=GATEWAY_MODEL,
            configuration_url=f"http://{runtime.host}",
        )

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.runtime.async_add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return True


class ZhongHongUnitEntity(Entity):
    """Base entity attached to one indoor AC device."""

    _attr_has_entity_name = True
    _attr_should_poll = False

    def __init__(self, runtime: ZhongHongRuntime, device: ZhongHongHVAC) -> None:
        self.runtime = runtime
        self._device = device
        device_info = DeviceInfo(
            identifiers={runtime.unit_identifier(device.addr_out, device.addr_in)},
            name=f"空调 {device.addr_out:02d}-{device.addr_in:02d}",
            manufacturer="Toshiba",
            model=INDOOR_MODEL,
        )
        if runtime.gateway_device_id:
            device_info["via_device_id"] = runtime.gateway_device_id
        self._attr_device_info = device_info

    async def async_added_to_hass(self) -> None:
        self.async_on_remove(self.runtime.async_add_listener(self.async_write_ha_state))

    @property
    def available(self) -> bool:
        return self.runtime.hub.connected
