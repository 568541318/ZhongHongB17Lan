"""Climate platform for Toshiba VRF indoor units."""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components.climate import (
    ATTR_HVAC_MODE,
    ClimateEntity,
    ClimateEntityFeature,
    HVACMode,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import ATTR_TEMPERATURE, UnitOfTemperature
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .climate_caps import (
    HYDRO_FAN_MODE_ERROR,
    HYDRO_HVAC_MODE_ERROR,
    climate_feature_names,
    climate_hvac_mode_names,
    climate_icon,
    climate_supports_fan,
)
from .climate_maps import (
    PROTOCOL_TO_FAN,
    PROTOCOL_TO_HVAC,
    protocol_fan_from_ha,
    protocol_mode_from_hvac,
)
from .const import DOMAIN, GATEWAY_OFFLINE_MESSAGE, SIGNAL_UNITS_CHANGED
from .entity import ZhongHongUnitEntity
from .entity_ids import suggested_entity_id
from .faults import format_error_code_hex, has_fault
from .runtime import ZhongHongRuntime

_LOGGER = logging.getLogger(__name__)

MODE_TO_STATE = {
    "AUTO": HVACMode.AUTO,
    "COOL": HVACMode.COOL,
    "HEAT": HVACMode.HEAT,
    "DRY": HVACMode.DRY,
    "FAN_ONLY": HVACMode.FAN_ONLY,
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up climate entities for discovered indoor units."""
    runtime: ZhongHongRuntime = hass.data[DOMAIN][entry.entry_id]
    known: set[tuple[int, int]] = set()

    @callback
    def _add_new_units() -> None:
        entities = []
        for key, device in runtime.units.items():
            if key in known:
                continue
            known.add(key)
            entities.append(ZhongHongClimate(runtime, device))
        if entities:
            async_add_entities(entities)

    _add_new_units()
    entry.async_on_unload(
        async_dispatcher_connect(
            hass, f"{SIGNAL_UNITS_CHANGED}_{entry.entry_id}", _add_new_units
        )
    )


class ZhongHongClimate(ZhongHongUnitEntity, ClimateEntity):
    """Representation of a Toshiba VRF indoor unit."""

    _attr_target_temperature_step = 1
    _attr_native_temperature_unit = UnitOfTemperature.CELSIUS
    _attr_name = None
    _attr_translation_key = "indoor_unit"

    def __init__(self, runtime: ZhongHongRuntime, device) -> None:
        super().__init__(runtime, device)
        self._attr_unique_id = (
            f"{runtime.entry.entry_id}_climate_{device.addr_out}_{device.addr_in}"
        )
        # HA Core 2026.12: assigning entity_id stores an unprefixed
        # suggested_object_id. Overriding suggested_object_id would still be
        # treated as object_id_base and prefixed with the device name.
        self.entity_id = suggested_entity_id("climate", device.addr_out, device.addr_in)

    @property
    def icon(self) -> str:
        return climate_icon(is_hydro=self.runtime.is_hydro_unit(self._device))

    @property
    def supported_features(self) -> ClimateEntityFeature:
        features = (
            ClimateEntityFeature.TARGET_TEMPERATURE
            | ClimateEntityFeature.TURN_OFF
            | ClimateEntityFeature.TURN_ON
        )
        if "FAN_MODE" in climate_feature_names(
            is_hydro=self.runtime.is_hydro_unit(self._device)
        ):
            features |= ClimateEntityFeature.FAN_MODE
        return features

    @property
    def hvac_modes(self) -> list[HVACMode]:
        return [
            HVACMode[name]
            for name in climate_hvac_mode_names(
                is_hydro=self.runtime.is_hydro_unit(self._device)
            )
        ]

    @property
    def hvac_mode(self) -> HVACMode | None:
        if self._device.switch_status is None:
            return None
        if not self._device.is_on:
            return HVACMode.OFF
        if self.runtime.is_hydro_unit(self._device):
            return HVACMode.HEAT
        operation = self._device.current_operation
        if operation is None:
            return None
        if isinstance(operation, int):
            return None
        mapped = PROTOCOL_TO_HVAC.get(str(operation))
        if mapped is None:
            return MODE_TO_STATE.get(str(operation))
        return HVACMode(mapped)

    @property
    def native_current_temperature(self) -> float | None:
        value = self._device.current_temperature
        if value is None:
            return None
        return float(value)

    @property
    def native_target_temperature(self) -> float | None:
        value = self._device.target_temperature
        if value is None:
            return None
        return float(value)

    @property
    def fan_mode(self) -> str | None:
        if not climate_supports_fan(is_hydro=self.runtime.is_hydro_unit(self._device)):
            return None
        current = self._device.current_fan_mode
        if current is None:
            return None
        if isinstance(current, int):
            return f"unknown_{current}"
        return PROTOCOL_TO_FAN.get(str(current))

    @property
    def fan_modes(self) -> list[str]:
        if not climate_supports_fan(is_hydro=self.runtime.is_hydro_unit(self._device)):
            return []
        modes = []
        for name in self._device.fan_list:
            mapped = PROTOCOL_TO_FAN.get(name)
            if mapped and mapped not in modes:
                modes.append(mapped)
        return modes

    @property
    def min_temp(self) -> float:
        # Override HA's cached_property so hydro/indoor limits can change live.
        low, _high = self.runtime.unit_temp_range(self._device)
        return low

    @property
    def max_temp(self) -> float:
        # Override HA's cached_property so a hydro unit can accept >30°C.
        _low, high = self.runtime.unit_temp_range(self._device)
        return high

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        error_code = self._device.error_code
        details = self.runtime.unit_fault_details(self._device)
        min_temp, max_temp = self.runtime.unit_temp_range(self._device)
        return {
            "error_code": error_code,
            "error_code_hex": format_error_code_hex(error_code),
            "has_fault": has_fault(error_code),
            "fault_description": details["fault_description"],
            "fault_meaning": details["fault_meaning"],
            "fault_cause": details["fault_cause"],
            "fault_action": details["fault_action"],
            "fault_fix": details["fault_fix"],
            "ascii_fault": self._device.ascii_fault,
            "unit_type": self.runtime.resolved_unit_kind(self._device),
            "min_temp": min_temp,
            "max_temp": max_temp,
            "addr_out": self._device.addr_out,
            "addr_in": self._device.addr_in,
        }

    def _raise_if_command_failed(self, sent: bool) -> None:
        if not self.runtime.hub.connected or not sent:
            raise HomeAssistantError(GATEWAY_OFFLINE_MESSAGE)

    async def _async_send_command(self, func, *args: Any) -> None:
        if not self.runtime.hub.connected:
            raise HomeAssistantError(GATEWAY_OFFLINE_MESSAGE)
        sent = await self.hass.async_add_executor_job(func, *args)
        self._raise_if_command_failed(bool(sent))

    def _raise_if_hydro_mode_unsupported(
        self, hvac_mode: HVACMode | str | None
    ) -> None:
        if hvac_mode is None:
            return
        if self.runtime.is_hydro_unit(self._device) and hvac_mode not in (
            HVACMode.HEAT,
            HVACMode.OFF,
        ):
            raise HomeAssistantError(HYDRO_HVAC_MODE_ERROR)

    async def async_turn_on(self) -> None:
        await self._async_send_command(self._device.turn_on)
        if (
            self.runtime.is_hydro_unit(self._device)
            and self._device.current_operation != "HEAT"
        ):
            await self._async_send_command(self._device.set_operation_mode, "HEAT")

    async def async_turn_off(self) -> None:
        await self._async_send_command(self._device.turn_off)

    async def async_set_temperature(self, **kwargs: Any) -> None:
        operation_mode = kwargs.get(ATTR_HVAC_MODE)
        self._raise_if_hydro_mode_unsupported(operation_mode)
        temperature = kwargs.get(ATTR_TEMPERATURE)
        if temperature is not None:
            await self._async_send_command(self._device.set_temperature, temperature)
        if operation_mode is not None:
            await self.async_set_hvac_mode(operation_mode)

    async def async_set_hvac_mode(self, hvac_mode: HVACMode) -> None:
        self._raise_if_hydro_mode_unsupported(hvac_mode)
        if hvac_mode == HVACMode.OFF:
            if self._device.is_on:
                await self.async_turn_off()
            return
        if not self._device.is_on:
            await self.async_turn_on()
        protocol_mode = protocol_mode_from_hvac(str(hvac_mode))
        if protocol_mode is None:
            _LOGGER.error("Unsupported HVAC mode: %s", hvac_mode)
            return
        await self._async_send_command(self._device.set_operation_mode, protocol_mode)

    async def async_set_fan_mode(self, fan_mode: str) -> None:
        if self.runtime.is_hydro_unit(self._device):
            _LOGGER.debug(
                "Ignoring fan mode %s for hydro unit %s-%s",
                fan_mode,
                self._device.addr_out,
                self._device.addr_in,
            )
            raise HomeAssistantError(HYDRO_FAN_MODE_ERROR)
        mapped_mode = protocol_fan_from_ha(fan_mode)
        if mapped_mode is None:
            _LOGGER.error("Unsupported fan mode: %s", fan_mode)
            return
        await self._async_send_command(self._device.set_fan_mode, mapped_mode)
