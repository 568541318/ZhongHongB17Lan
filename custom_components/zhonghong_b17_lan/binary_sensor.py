"""Binary sensors for unit faults and gateway connectivity."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SIGNAL_UNITS_CHANGED
from .entity import ZhongHongGatewayEntity, ZhongHongUnitEntity
from .entity_ids import suggested_entity_id
from .runtime import ZhongHongRuntime


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    runtime: ZhongHongRuntime = hass.data[DOMAIN][entry.entry_id]
    known: set[tuple[int, int]] = set()

    async_add_entities([ZhongHongGatewayConnectivity(runtime)])

    @callback
    def _add_new_units() -> None:
        entities = []
        for key, device in runtime.units.items():
            if key in known:
                continue
            known.add(key)
            entities.append(ZhongHongUnitFaultBinarySensor(runtime, device))
        if entities:
            async_add_entities(entities)

    _add_new_units()
    entry.async_on_unload(
        async_dispatcher_connect(
            hass, f"{SIGNAL_UNITS_CHANGED}_{entry.entry_id}", _add_new_units
        )
    )


class ZhongHongGatewayConnectivity(ZhongHongGatewayEntity, BinarySensorEntity):
    """Gateway TCP connectivity."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "gateway_connectivity"

    def __init__(self, runtime: ZhongHongRuntime) -> None:
        super().__init__(runtime)
        self._attr_unique_id = f"{runtime.entry.entry_id}_gateway_connectivity"

    @property
    def is_on(self) -> bool:
        return bool(self.runtime.hub.connected)


class ZhongHongUnitFaultBinarySensor(ZhongHongUnitEntity, BinarySensorEntity):
    """Problem sensor: on when the indoor unit reports a non-zero fault code."""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "unit_fault"

    def __init__(self, runtime: ZhongHongRuntime, device) -> None:
        super().__init__(runtime, device)
        self._attr_unique_id = (
            f"{runtime.entry.entry_id}_fault_{device.addr_out}_{device.addr_in}"
        )
        self.entity_id = suggested_entity_id(
            "binary_sensor", device.addr_out, device.addr_in, "fault"
        )

    @property
    def is_on(self) -> bool | None:
        error_code = self._device.error_code
        if error_code is None:
            return None
        return int(error_code) != 0

    @property
    def extra_state_attributes(self) -> dict:
        details = self.runtime.unit_fault_details(self._device)
        return {
            "error_code": self._device.error_code,
            "fault_description": details["fault_description"],
            "fault_meaning": details["fault_meaning"],
            "fault_cause": details["fault_cause"],
            "fault_action": details["fault_action"],
            "fault_fix": details["fault_fix"],
            "ascii_fault": self._device.ascii_fault,
        }
