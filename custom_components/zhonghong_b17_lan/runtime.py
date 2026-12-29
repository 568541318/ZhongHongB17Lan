"""Runtime coordinator for one ZhongHong B17 config entry."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_ENABLE_ASCII_FAULT_QUERY,
    CONF_FAULT_MAPPING,
    CONF_GATEWAY_ADDRESS,
    CONF_SCAN_INTERVAL,
    DEFAULT_ENABLE_ASCII_FAULT_QUERY,
    DEFAULT_GATEWAY_ADDRESS,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .faults import parse_fault_mapping, resolve_fault_description
from .zhong_hong_b17_hvac.hub import ZhongHongGateway
from .zhong_hong_b17_hvac.hvac import HVAC as ZhongHongHVAC

_LOGGER = logging.getLogger(__name__)


class ZhongHongRuntime:
    """Owns the gateway connection, indoor units, and HA update fan-out."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.host: str = entry.data[CONF_HOST]
        self.port: int = entry.data.get(CONF_PORT, DEFAULT_PORT)
        self.gw_addr: int = entry.data.get(
            CONF_GATEWAY_ADDRESS, DEFAULT_GATEWAY_ADDRESS
        )
        self.hub = ZhongHongGateway(
            self.host,
            self.port,
            self.gw_addr,
            enable_ascii_fault_query=self.enable_ascii_fault_query,
        )
        self.units: dict[tuple[int, int], ZhongHongHVAC] = {}
        self._listeners: list[Callable[[], None]] = []
        self._unsub_poll: Callable[[], None] | None = None
        self._online: dict[tuple[int, int], int] = {}
        self.gateway_device_id: str | None = None
        self.applied_options: dict[str, Any] = dict(entry.options)

        self.hub.add_event_callback(self._on_hub_event)
        self.hub.add_online_callback(self._on_online)

    @property
    def scan_interval(self) -> int:
        return int(self.entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL))

    @property
    def enable_ascii_fault_query(self) -> bool:
        return bool(
            self.entry.options.get(
                CONF_ENABLE_ASCII_FAULT_QUERY, DEFAULT_ENABLE_ASCII_FAULT_QUERY
            )
        )

    @property
    def fault_mapping(self) -> dict[int, str]:
        return parse_fault_mapping(self.entry.options.get(CONF_FAULT_MAPPING, ""))

    @property
    def gateway_identifier(self) -> tuple[str, str]:
        return (DOMAIN, f"{self.entry.entry_id}_gateway")

    def unit_identifier(self, addr_out: int, addr_in: int) -> tuple[str, str]:
        return (DOMAIN, f"{self.entry.entry_id}_{addr_out}_{addr_in}")

    def async_add_listener(self, listener: Callable[[], None]) -> Callable[[], None]:
        self._listeners.append(listener)

        def _remove() -> None:
            if listener in self._listeners:
                self._listeners.remove(listener)

        return _remove

    @callback
    def _async_notify(self) -> None:
        for listener in list(self._listeners):
            listener()

    def _notify_threadsafe(self) -> None:
        self.hass.loop.call_soon_threadsafe(self._async_notify)

    def _on_hub_event(self, _event: dict[str, Any]) -> None:
        self._notify_threadsafe()

    def _on_unit_update(self, _device: ZhongHongHVAC) -> None:
        self._notify_threadsafe()

    def _on_online(self, records: list[tuple[int, int, int]]) -> None:
        added = False
        for addr_out, addr_in, online_status in records:
            self._online[(addr_out, addr_in)] = online_status
            if (addr_out, addr_in) not in self.units:
                self._add_unit(addr_out, addr_in)
                added = True
        if added:
            self.hass.loop.call_soon_threadsafe(self._async_units_changed)
        else:
            self._notify_threadsafe()

    @callback
    def _async_units_changed(self) -> None:
        self.hass.data.setdefault(DOMAIN, {})
        self._async_notify()
        from homeassistant.helpers.dispatcher import async_dispatcher_send

        from .const import SIGNAL_UNITS_CHANGED

        async_dispatcher_send(
            self.hass, f"{SIGNAL_UNITS_CHANGED}_{self.entry.entry_id}"
        )

    def _add_unit(self, addr_out: int, addr_in: int) -> ZhongHongHVAC:
        device = ZhongHongHVAC(self.hub, addr_out, addr_in)
        device.register_update_callback(self._on_unit_update)
        self.units[(addr_out, addr_in)] = device
        return device

    def _discover_and_start(self) -> list[tuple[int, int]]:
        discovered = self.hub.discovery_ac()
        return discovered

    async def async_setup(self) -> None:
        discovered = await self.hass.async_add_executor_job(self._discover_and_start)
        if not discovered and not self.hub.connected:
            raise OSError(
                f"Unable to connect to ZhongHong gateway {self.host}:{self.port}"
            )
        if not discovered:
            _LOGGER.warning(
                "No indoor units discovered on ZhongHong gateway %s:%s",
                self.host,
                self.port,
            )
        for addr_out, addr_in in discovered:
            self._add_unit(addr_out, addr_in)

        await self.hass.async_add_executor_job(self.hub.start_listen)
        await self.hass.async_add_executor_job(self.hub.query_all_status)
        if self.enable_ascii_fault_query:
            await self.hass.async_add_executor_job(self.hub.query_ascii_faults)
        self._async_setup_polling()

    def _async_setup_polling(self) -> None:
        if self._unsub_poll is not None:
            self._unsub_poll()
            self._unsub_poll = None
        interval = self.scan_interval
        if interval <= 0:
            return

        async def _poll(_now) -> None:
            await self.async_refresh()

        self._unsub_poll = async_track_time_interval(
            self.hass, _poll, timedelta(seconds=interval)
        )

    async def async_refresh(self) -> None:
        await self.hass.async_add_executor_job(self.hub.query_all_status)
        if self.enable_ascii_fault_query:
            await self.hass.async_add_executor_job(self.hub.query_ascii_faults)

    async def async_rescan(self) -> None:
        await self.hass.async_add_executor_job(self.hub.query_online)
        await self.async_refresh()

    async def async_shutdown(self) -> None:
        if self._unsub_poll is not None:
            self._unsub_poll()
            self._unsub_poll = None
        await self.hass.async_add_executor_job(self.hub.stop_listen)

    def unit_snapshot(self, device: ZhongHongHVAC) -> dict[str, Any]:
        error_code = device.error_code
        mapping = self.fault_mapping
        return {
            "addr_out": device.addr_out,
            "addr_in": device.addr_in,
            "address": f"{device.addr_out:02d}-{device.addr_in:02d}",
            "name": f"空调 {device.addr_out:02d}-{device.addr_in:02d}",
            "is_on": device.is_on if device.switch_status is not None else None,
            "switch_status": device.switch_status,
            "mode": device.current_operation,
            "fan_mode": device.current_fan_mode,
            "target_temperature": device.target_temperature,
            "current_temperature": device.current_temperature,
            "error_code": error_code,
            "error_code_hex": None
            if error_code is None
            else f"0x{int(error_code):02X}",
            "has_fault": None if error_code is None else int(error_code) != 0,
            "fault_description": resolve_fault_description(
                error_code, mapping, device.ascii_fault
            ),
            "ascii_fault": device.ascii_fault,
            "online": self._online.get((device.addr_out, device.addr_in)),
        }

    def snapshot(self) -> dict[str, Any]:
        stats = self.hub.connection_stats()
        return {
            "entry_id": self.entry.entry_id,
            "host": self.host,
            "port": self.port,
            "gateway_address": self.gw_addr,
            "scan_interval": self.scan_interval,
            "enable_ascii_fault_query": self.enable_ascii_fault_query,
            "fault_mapping": {
                f"0x{code:02X}": label for code, label in self.fault_mapping.items()
            },
            "gateway": stats,
            "units": [
                self.unit_snapshot(device) for _, device in sorted(self.units.items())
            ],
            "events": self.hub.snapshot_events(),
            "frames": self.hub.snapshot_frames(),
        }
