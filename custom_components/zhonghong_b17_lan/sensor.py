"""Diagnostic sensors for indoor unit fault codes."""

from __future__ import annotations

from homeassistant.components.sensor import SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN, SIGNAL_UNITS_CHANGED
from .entity import ZhongHongUnitEntity
from .entity_ids import suggested_entity_id
from .faults import format_error_code_hex
from .runtime import ZhongHongRuntime


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    runtime: ZhongHongRuntime = hass.data[DOMAIN][entry.entry_id]
    known: set[tuple[int, int]] = set()

    @callback
    def _add_new_units() -> None:
        entities = []
        for key, device in runtime.units.items():
            if key in known:
                continue
            known.add(key)
            entities.append(ZhongHongFaultCodeSensor(runtime, device))
            entities.append(ZhongHongFaultDescriptionSensor(runtime, device))
        if entities:
            async_add_entities(entities)

    _add_new_units()
    entry.async_on_unload(
        async_dispatcher_connect(
            hass, f"{SIGNAL_UNITS_CHANGED}_{entry.entry_id}", _add_new_units
        )
    )


class ZhongHongFaultCodeSensor(ZhongHongUnitEntity, SensorEntity):
    """Raw fault code as hex, unknown while unread."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "fault_code"

    def __init__(self, runtime: ZhongHongRuntime, device) -> None:
        super().__init__(runtime, device)
        self._attr_unique_id = (
            f"{runtime.entry.entry_id}_fault_code_{device.addr_out}_{device.addr_in}"
        )
        self.entity_id = suggested_entity_id(
            "sensor", device.addr_out, device.addr_in, "fault_code"
        )

    @property
    def native_value(self) -> str | None:
        return format_error_code_hex(self._device.error_code)

    @property
    def extra_state_attributes(self) -> dict:
        details = self.runtime.unit_fault_details(self._device)
        return {
            "error_code": self._device.error_code,
            "ascii_fault": self._device.ascii_fault,
            "fault_meaning": details["fault_meaning"],
            "fault_cause": details["fault_cause"],
            "fault_action": details["fault_action"],
            "fault_fix": details["fault_fix"],
        }


class ZhongHongFaultDescriptionSensor(ZhongHongUnitEntity, SensorEntity):
    """Mapped fault description, unknown while unread."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_translation_key = "fault_description"

    def __init__(self, runtime: ZhongHongRuntime, device) -> None:
        super().__init__(runtime, device)
        self._attr_unique_id = (
            f"{runtime.entry.entry_id}_fault_desc_{device.addr_out}_{device.addr_in}"
        )
        self.entity_id = suggested_entity_id(
            "sensor", device.addr_out, device.addr_in, "fault_description"
        )

    @property
    def native_value(self) -> str | None:
        return self.runtime.unit_fault_details(self._device)["fault_description"]

    @property
    def extra_state_attributes(self) -> dict:
        details = self.runtime.unit_fault_details(self._device)
        return {
            "fault_meaning": details["fault_meaning"],
            "fault_cause": details["fault_cause"],
            "fault_action": details["fault_action"],
            "fault_fix": details["fault_fix"],
            "ascii_fault": self._device.ascii_fault,
        }
