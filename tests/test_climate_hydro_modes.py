"""Hydro climate entities only advertise and accept heat / off."""

from __future__ import annotations

import asyncio
import importlib
import sys
import types
from enum import Flag, StrEnum, auto
from pathlib import Path
from types import SimpleNamespace

import pytest

from climate_caps import HYDRO_HVAC_MODE_ERROR

INTEGRATION_ROOT = (
    Path(__file__).resolve().parents[1] / "custom_components" / "zhonghong_b17_lan"
)


def _homeassistant_installed() -> bool:
    """Return True when a real Home Assistant package is importable."""
    try:
        import homeassistant
    except ImportError:
        return False
    return getattr(homeassistant, "__file__", None) is not None


def _install_homeassistant_stubs() -> None:
    """Load climate.py without a Home Assistant install."""
    if _homeassistant_installed():
        return
    if "homeassistant.components.climate" in sys.modules:
        return

    def _module(name: str) -> types.ModuleType:
        module = types.ModuleType(name)
        sys.modules[name] = module
        return module

    homeassistant = _module("homeassistant")
    components = _module("homeassistant.components")
    climate = _module("homeassistant.components.climate")
    config_entries = _module("homeassistant.config_entries")
    const = _module("homeassistant.const")
    core = _module("homeassistant.core")
    exceptions = _module("homeassistant.exceptions")
    helpers = _module("homeassistant.helpers")
    dispatcher = _module("homeassistant.helpers.dispatcher")
    entity_platform = _module("homeassistant.helpers.entity_platform")
    device_registry = _module("homeassistant.helpers.device_registry")
    entity = _module("homeassistant.helpers.entity")
    event = _module("homeassistant.helpers.event")
    area_registry = _module("homeassistant.helpers.area_registry")
    entity_registry = _module("homeassistant.helpers.entity_registry")

    class HVACMode(StrEnum):
        OFF = "off"
        HEAT = "heat"
        COOL = "cool"
        AUTO = "auto"
        DRY = "dry"
        FAN_ONLY = "fan_only"

    class ClimateEntityFeature(Flag):
        TARGET_TEMPERATURE = auto()
        FAN_MODE = auto()
        TURN_OFF = auto()
        TURN_ON = auto()

    class ClimateEntity:
        pass

    class Entity:
        pass

    class HomeAssistantError(Exception):
        pass

    class UnitOfTemperature:
        CELSIUS = "°C"

    def callback(func):
        return func

    climate.ATTR_HVAC_MODE = "hvac_mode"
    climate.ClimateEntity = ClimateEntity
    climate.ClimateEntityFeature = ClimateEntityFeature
    climate.HVACMode = HVACMode
    config_entries.ConfigEntry = object
    const.ATTR_TEMPERATURE = "temperature"
    const.CONF_HOST = "host"
    const.CONF_PORT = "port"
    const.UnitOfTemperature = UnitOfTemperature
    core.HomeAssistant = object
    core.callback = callback
    exceptions.HomeAssistantError = HomeAssistantError
    dispatcher.async_dispatcher_connect = lambda *args, **kwargs: lambda: None
    entity_platform.AddEntitiesCallback = object
    device_registry.DeviceInfo = dict
    entity.Entity = Entity
    event.async_track_time_interval = lambda *args, **kwargs: lambda: None
    helpers.area_registry = area_registry
    helpers.device_registry = device_registry
    helpers.entity_registry = entity_registry
    helpers.dispatcher = dispatcher
    helpers.entity_platform = entity_platform
    helpers.entity = entity
    helpers.event = event
    components.climate = climate
    homeassistant.components = components
    homeassistant.config_entries = config_entries
    homeassistant.const = const
    homeassistant.core = core
    homeassistant.exceptions = exceptions
    homeassistant.helpers = helpers


def _load_climate_module():
    """Import climate.py without executing the integration package __init__."""
    package_name = "custom_components.zhonghong_b17_lan"
    if package_name not in sys.modules:
        custom_components = sys.modules.get("custom_components")
        if custom_components is None:
            custom_components = types.ModuleType("custom_components")
            custom_components.__path__ = [str(INTEGRATION_ROOT.parent)]
            sys.modules["custom_components"] = custom_components
        package = types.ModuleType(package_name)
        package.__path__ = [str(INTEGRATION_ROOT)]
        package.__package__ = package_name
        sys.modules[package_name] = package
    return importlib.import_module(f"{package_name}.climate")


if _homeassistant_installed():
    from custom_components.zhonghong_b17_lan.climate import ZhongHongClimate
    from homeassistant.components.climate import HVACMode
    from homeassistant.exceptions import HomeAssistantError
else:
    _install_homeassistant_stubs()
    ZhongHongClimate = _load_climate_module().ZhongHongClimate
    HVACMode = sys.modules["homeassistant.components.climate"].HVACMode
    HomeAssistantError = sys.modules["homeassistant.exceptions"].HomeAssistantError


class _Device:
    def __init__(
        self,
        *,
        switch_status: str | None = "ON",
        current_operation: str | None = "COOL",
    ) -> None:
        self.addr_out = 1
        self.addr_in = 2
        self.switch_status = switch_status
        self.current_operation = current_operation
        self.current_fan_mode = "LOW"
        self.fan_list = ["AUTO", "LOW", "MID", "HIGH"]
        self.current_temperature = 32
        self.target_temperature = 40
        self.error_code = 0
        self.ascii_fault = None
        self.commands: list[tuple] = []

    @property
    def is_on(self) -> bool:
        return self.switch_status == "ON"

    def turn_on(self) -> bool:
        self.commands.append(("turn_on",))
        self.switch_status = "ON"
        return True

    def turn_off(self) -> bool:
        self.commands.append(("turn_off",))
        self.switch_status = "OFF"
        return True

    def set_operation_mode(self, mode: str) -> bool:
        self.commands.append(("set_operation_mode", mode))
        self.current_operation = mode
        return True

    def set_temperature(self, temperature: float) -> bool:
        self.commands.append(("set_temperature", temperature))
        return True

    def set_fan_mode(self, fan_mode: str) -> bool:
        self.commands.append(("set_fan_mode", fan_mode))
        return True


class _Runtime:
    def __init__(self, *, hydro: bool) -> None:
        self._hydro = hydro
        self.entry = SimpleNamespace(entry_id="entry1")
        self.hub = SimpleNamespace(connected=True)
        self.gateway_device_id = None

    def is_hydro_unit(self, device: _Device) -> bool:
        return self._hydro

    def unit_identifier(self, addr_out: int, addr_in: int) -> tuple[str, str]:
        return ("zhonghong_b17_lan", f"{addr_out}-{addr_in}")

    def resolved_unit_kind(self, device: _Device) -> str:
        return "hydro" if self._hydro else "indoor"

    def unit_temp_range(self, device: _Device) -> tuple[float, float]:
        return (20.0, 55.0) if self._hydro else (16.0, 30.0)

    def unit_fault_details(self, device: _Device) -> dict[str, str | None]:
        return {
            "fault_description": None,
            "fault_meaning": None,
            "fault_cause": None,
            "fault_action": None,
            "fault_fix": None,
        }


class _Hass:
    async def async_add_executor_job(self, func, *args):
        return func(*args)


def _climate(*, hydro: bool, device: _Device | None = None) -> ZhongHongClimate:
    entity = ZhongHongClimate(_Runtime(hydro=hydro), device or _Device())
    entity.hass = _Hass()
    return entity


def test_hydro_hvac_modes_are_heat_and_off_only() -> None:
    hydro = _climate(hydro=True)
    indoor = _climate(hydro=False)
    assert hydro.hvac_modes == [HVACMode.HEAT, HVACMode.OFF]
    assert indoor.hvac_modes == [
        HVACMode.AUTO,
        HVACMode.COOL,
        HVACMode.HEAT,
        HVACMode.DRY,
        HVACMode.FAN_ONLY,
        HVACMode.OFF,
    ]


def test_hydro_hvac_mode_reports_heat_or_off() -> None:
    on_device = _Device(switch_status="ON", current_operation="COOL")
    off_device = _Device(switch_status="OFF", current_operation="HEAT")
    unknown_device = _Device(switch_status=None, current_operation="HEAT")
    assert _climate(hydro=True, device=on_device).hvac_mode == HVACMode.HEAT
    assert _climate(hydro=True, device=off_device).hvac_mode == HVACMode.OFF
    assert _climate(hydro=True, device=unknown_device).hvac_mode is None
    indoor_on = _Device(switch_status="ON", current_operation="COOL")
    assert _climate(hydro=False, device=indoor_on).hvac_mode == HVACMode.COOL


@pytest.mark.parametrize(
    "mode",
    [HVACMode.COOL, HVACMode.AUTO, HVACMode.DRY, HVACMode.FAN_ONLY],
)
def test_hydro_rejects_unsupported_hvac_modes_without_gateway_command(
    mode: HVACMode,
) -> None:
    device = _Device(switch_status="ON", current_operation="HEAT")
    entity = _climate(hydro=True, device=device)
    with pytest.raises(HomeAssistantError, match=HYDRO_HVAC_MODE_ERROR):
        asyncio.run(entity.async_set_hvac_mode(mode))
    assert device.commands == []


def test_hydro_accepts_heat_and_off() -> None:
    device = _Device(switch_status="OFF", current_operation="HEAT")
    entity = _climate(hydro=True, device=device)
    asyncio.run(entity.async_set_hvac_mode(HVACMode.HEAT))
    assert ("turn_on",) in device.commands
    assert ("set_operation_mode", "HEAT") in device.commands
    device.commands.clear()
    asyncio.run(entity.async_set_hvac_mode(HVACMode.OFF))
    assert device.commands == [("turn_off",)]


def test_indoor_still_accepts_cool() -> None:
    device = _Device(switch_status="ON", current_operation="HEAT")
    entity = _climate(hydro=False, device=device)
    asyncio.run(entity.async_set_hvac_mode(HVACMode.COOL))
    assert device.commands == [("set_operation_mode", "COOL")]


def test_hydro_set_temperature_rejects_cool_before_any_command() -> None:
    device = _Device(switch_status="ON", current_operation="HEAT")
    entity = _climate(hydro=True, device=device)
    with pytest.raises(HomeAssistantError, match=HYDRO_HVAC_MODE_ERROR):
        asyncio.run(
            entity.async_set_temperature(temperature=45, hvac_mode=HVACMode.COOL)
        )
    assert device.commands == []


def test_hydro_rejects_cool_while_off_without_turning_on() -> None:
    device = _Device(switch_status="OFF", current_operation="HEAT")
    entity = _climate(hydro=True, device=device)
    with pytest.raises(HomeAssistantError, match=HYDRO_HVAC_MODE_ERROR):
        asyncio.run(entity.async_set_hvac_mode(HVACMode.COOL))
    assert device.commands == []
    assert device.is_on is False


def test_hydro_turn_on_forces_heat_when_leftover_mode_is_not_heat() -> None:
    device = _Device(switch_status="OFF", current_operation="COOL")
    entity = _climate(hydro=True, device=device)
    asyncio.run(entity.async_turn_on())
    assert device.commands == [("turn_on",), ("set_operation_mode", "HEAT")]
    device.commands.clear()
    device.current_operation = "HEAT"
    asyncio.run(entity.async_turn_on())
    assert device.commands == [("turn_on",)]


def test_live_switching_between_hydro_and_indoor_updates_hvac_modes() -> None:
    runtime = _Runtime(hydro=False)
    entity = ZhongHongClimate(runtime, _Device())
    entity.hass = _Hass()
    assert entity.hvac_modes == [
        HVACMode.AUTO,
        HVACMode.COOL,
        HVACMode.HEAT,
        HVACMode.DRY,
        HVACMode.FAN_ONLY,
        HVACMode.OFF,
    ]
    runtime._hydro = True
    assert entity.hvac_modes == [HVACMode.HEAT, HVACMode.OFF]
    runtime._hydro = False
    assert entity.hvac_modes[0] == HVACMode.AUTO
    assert HVACMode.COOL in entity.hvac_modes
