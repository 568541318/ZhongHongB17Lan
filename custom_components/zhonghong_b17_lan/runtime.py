"""Runtime coordinator for one ZhongHong B17 config entry."""

from __future__ import annotations

import logging
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import area_registry as ar
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    ASCII_FAULT_NO_REPLY_MESSAGE,
    ASCII_FAULT_QUERY_TIMEOUT,
    ASCII_FAULT_REPLY_MESSAGE,
    CONF_ENABLE_ASCII_FAULT_QUERY,
    CONF_FAULT_MAPPING,
    CONF_GATEWAY_ADDRESS,
    CONF_HYDRO_MAX_TEMP,
    CONF_HYDRO_MIN_TEMP,
    CONF_SCAN_INTERVAL,
    CONF_UNIT_TYPES,
    DEFAULT_ENABLE_ASCII_FAULT_QUERY,
    DEFAULT_GATEWAY_ADDRESS,
    DEFAULT_HYDRO_MAX_TEMP,
    DEFAULT_HYDRO_MIN_TEMP,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .faults import parse_fault_mapping, resolve_fault_details
from .names import (
    fallback_unit_name,
    registry_event_is_relevant,
    resolve_unit_identity,
    subscribe_registry_updates,
)
from .toshiba_fault_codes import catalog_as_list
from .unit_types import (
    configured_unit_type,
    fault_family_for_kind,
    parse_unit_types,
    resolve_unit_kind,
    serialize_unit_types,
    should_skip_hydro_batch_cool,
    temperature_range,
    unit_address_key,
)
from .zhong_hong_b17_hvac.hub import ZhongHongGateway
from .zhong_hong_b17_hvac.hvac import HVAC as ZhongHongHVAC
from .zhong_hong_b17_hvac.protocol import normalize_ascii_fault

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
        self._unsub_registry: Callable[[], None] | None = None
        self._online: dict[tuple[int, int], int] = {}
        self._auto_hydro: set[tuple[int, int]] = set()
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
    def unit_types(self) -> dict[str, str]:
        return parse_unit_types(self.entry.options.get(CONF_UNIT_TYPES, {}))

    @property
    def hydro_min_temp(self) -> float:
        return float(
            self.entry.options.get(CONF_HYDRO_MIN_TEMP, DEFAULT_HYDRO_MIN_TEMP)
        )

    @property
    def hydro_max_temp(self) -> float:
        return float(
            self.entry.options.get(CONF_HYDRO_MAX_TEMP, DEFAULT_HYDRO_MAX_TEMP)
        )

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

    def _on_unit_update(self, device: ZhongHongHVAC) -> None:
        self._remember_auto_hydro(device)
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

    def _remember_auto_hydro(self, device: ZhongHongHVAC) -> None:
        configured = configured_unit_type(
            self.unit_types, device.addr_out, device.addr_in
        )
        _kind, detected = resolve_unit_kind(
            configured,
            device.target_temperature,
            (device.addr_out, device.addr_in) in self._auto_hydro,
        )
        if detected:
            self._auto_hydro.add((device.addr_out, device.addr_in))

    def resolved_unit_kind(self, device: ZhongHongHVAC) -> str:
        configured = configured_unit_type(
            self.unit_types, device.addr_out, device.addr_in
        )
        kind, detected = resolve_unit_kind(
            configured,
            device.target_temperature,
            (device.addr_out, device.addr_in) in self._auto_hydro,
        )
        if detected:
            self._auto_hydro.add((device.addr_out, device.addr_in))
        return kind

    def is_hydro_unit(self, device: ZhongHongHVAC) -> bool:
        return self.resolved_unit_kind(device) == "hydro"

    def unit_temp_range(self, device: ZhongHongHVAC) -> tuple[float, float]:
        return temperature_range(
            self.resolved_unit_kind(device),
            self.hydro_min_temp,
            self.hydro_max_temp,
        )

    def unit_fault_family(self, device: ZhongHongHVAC) -> str:
        return fault_family_for_kind(self.resolved_unit_kind(device))

    def unit_fault_details(self, device: ZhongHongHVAC) -> dict[str, Any]:
        return resolve_fault_details(
            device.error_code,
            self.fault_mapping,
            normalize_ascii_fault(device.ascii_fault),
            self.unit_fault_family(device),
        )

    def _lookup_registry_identity(self, addr_out: int, addr_in: int) -> dict[str, Any]:
        device_reg = dr.async_get(self.hass)
        entity_reg = er.async_get(self.hass)
        area_reg = ar.async_get(self.hass)
        device = device_reg.async_get_device(
            identifiers={self.unit_identifier(addr_out, addr_in)}
        )
        climate_entity = None
        if device is not None:
            for entry in er.async_entries_for_device(entity_reg, device.id):
                if entry.domain == "climate":
                    climate_entity = entry
                    break
        area = None
        area_id = None
        if climate_entity is not None and climate_entity.area_id:
            area_id = climate_entity.area_id
        elif device is not None:
            area_id = device.area_id
        if area_id:
            area = area_reg.async_get_area(area_id)
        return resolve_unit_identity(
            addr_out=addr_out,
            addr_in=addr_in,
            device=device,
            climate_entity=climate_entity,
            area=area,
        )

    def _registry_watch_ids(self) -> tuple[set[str], set[str], set[str]]:
        device_ids: set[str] = set()
        entity_ids: set[str] = set()
        area_ids: set[str] = set()
        device_reg = dr.async_get(self.hass)
        entity_reg = er.async_get(self.hass)
        identifiers = [self.gateway_identifier]
        identifiers.extend(
            self.unit_identifier(addr_out, addr_in) for addr_out, addr_in in self.units
        )
        for identifier in identifiers:
            device = device_reg.async_get_device(identifiers={identifier})
            if device is None:
                continue
            device_ids.add(device.id)
            if device.area_id:
                area_ids.add(device.area_id)
            for entry in er.async_entries_for_device(entity_reg, device.id):
                entity_ids.add(entry.entity_id)
                if entry.area_id:
                    area_ids.add(entry.area_id)
        if self.gateway_device_id:
            device_ids.add(self.gateway_device_id)
        return device_ids, entity_ids, area_ids

    @callback
    def _on_registry_updated(self, event: Any) -> None:
        event_type = getattr(event, "event_type", "") or ""
        event_data = getattr(event, "data", None) or {}
        device_ids, entity_ids, area_ids = self._registry_watch_ids()
        if not registry_event_is_relevant(
            event_type,
            event_data,
            device_ids=device_ids,
            entity_ids=entity_ids,
            area_ids=area_ids,
            config_entry_id=self.entry.entry_id,
        ):
            return
        self._async_notify()

    def async_start_registry_listeners(self) -> None:
        """Refresh snapshots when HA device, entity, or area names change."""
        if self._unsub_registry is not None:
            return

        def _listen(event_type: str, handler: Callable[..., Any]) -> Callable[[], None]:
            return self.hass.bus.async_listen(event_type, handler)

        self._unsub_registry = subscribe_registry_updates(
            _listen, self._on_registry_updated
        )

    def async_stop_registry_listeners(self) -> None:
        if self._unsub_registry is not None:
            self._unsub_registry()
            self._unsub_registry = None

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

    async def async_query_ascii_faults_once(
        self, timeout: float = ASCII_FAULT_QUERY_TIMEOUT
    ) -> dict[str, Any]:
        """Send one 0x50 0x04 query without enabling periodic ASCII polling."""
        before = self.hub.ascii_fault_reply_count()
        sent = await self.hass.async_add_executor_job(
            lambda: self.hub.query_ascii_faults(force=True)
        )
        if not sent:
            return {
                "ok": False,
                "replied": False,
                "message": "无法向网关发送 0x50 0x04 查询",
                "snapshot": self.snapshot(),
            }
        replied = await self.hass.async_add_executor_job(
            self.hub.wait_for_ascii_fault_reply, before, timeout
        )
        if replied:
            self._async_notify()
            return {
                "ok": True,
                "replied": True,
                "message": ASCII_FAULT_REPLY_MESSAGE,
                "snapshot": self.snapshot(),
            }
        return {
            "ok": True,
            "replied": False,
            "message": ASCII_FAULT_NO_REPLY_MESSAGE,
            "snapshot": self.snapshot(),
        }

    def set_unit_type(
        self, addr_out: int, addr_in: int, unit_type: str
    ) -> dict[str, str]:
        """Persist a per-unit type override without dropping the TCP session."""
        mapping = dict(self.unit_types)
        mapping[unit_address_key(addr_out, addr_in)] = unit_type
        stored = serialize_unit_types(mapping)
        options = dict(self.entry.options)
        options[CONF_UNIT_TYPES] = stored
        self.hass.config_entries.async_update_entry(self.entry, options=options)
        self.applied_options = dict(options)
        key = (addr_out, addr_in)
        if unit_type != "auto":
            self._auto_hydro.discard(key)
        self._async_notify()
        return stored

    def filter_batch_targets(
        self,
        devices: list[ZhongHongHVAC],
        *,
        hvac_mode: str | None,
        explicitly_selected: bool,
        skip_hydro: bool = True,
    ) -> list[ZhongHongHVAC]:
        """Drop hydro units from an unscoped batch-cool command."""
        mode = str(hvac_mode or "").lower()
        if mode != "cool":
            return devices
        kept: list[ZhongHongHVAC] = []
        for device in devices:
            if should_skip_hydro_batch_cool(
                is_hydro=self.is_hydro_unit(device),
                explicitly_selected=explicitly_selected,
                skip_hydro=skip_hydro,
            ):
                continue
            kept.append(device)
        return kept

    async def async_shutdown(self) -> None:
        self.async_stop_registry_listeners()
        if self._unsub_poll is not None:
            self._unsub_poll()
            self._unsub_poll = None
        await self.hass.async_add_executor_job(self.hub.stop_listen)

    def unit_snapshot(self, device: ZhongHongHVAC) -> dict[str, Any]:
        error_code = device.error_code
        identity = self._lookup_registry_identity(device.addr_out, device.addr_in)
        kind = self.resolved_unit_kind(device)
        min_temp, max_temp = self.unit_temp_range(device)
        details = self.unit_fault_details(device)
        fallback = fallback_unit_name(device.addr_out, device.addr_in)
        return {
            "addr_out": device.addr_out,
            "addr_in": device.addr_in,
            "address": f"{device.addr_out:02d}-{device.addr_in:02d}",
            "name": fallback,
            "display_name": identity["display_name"],
            "area_id": identity["area_id"],
            "area_name": identity["area_name"],
            "device_id": identity["device_id"],
            "entity_id": identity.get("entity_id"),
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
            "fault_description": details["fault_description"],
            "fault_meaning": details["fault_meaning"],
            "fault_cause": details["fault_cause"],
            "fault_action": details["fault_action"],
            "fault_fix": details["fault_fix"],
            "fault_code_ascii": details["fault_code_ascii"],
            "fault_family": details["fault_family"],
            "fault_action_label": details["fault_action_label"],
            "ascii_fault": normalize_ascii_fault(device.ascii_fault),
            "online": self._online.get((device.addr_out, device.addr_in)),
            "unit_type": configured_unit_type(
                self.unit_types, device.addr_out, device.addr_in
            ),
            "resolved_type": kind,
            "is_hydro": kind == "hydro",
            "min_temp": min_temp,
            "max_temp": max_temp,
        }

    def _enrich_events(self, events: list[dict[str, Any]]) -> list[dict[str, Any]]:
        enriched: list[dict[str, Any]] = []
        for event in events:
            item = dict(event)
            addr_out = item.get("addr_out")
            addr_in = item.get("addr_in")
            device = None
            if addr_out is not None and addr_in is not None:
                device = self.units.get((int(addr_out), int(addr_in)))
            family = self.unit_fault_family(device) if device is not None else None
            details = resolve_fault_details(
                item.get("error_code"),
                self.fault_mapping,
                normalize_ascii_fault(item.get("ascii_fault")),
                family,
            )
            if details.get("fault_meaning"):
                item["fault_meaning"] = details["fault_meaning"]
                item["fault_cause"] = details["fault_cause"]
                item["fault_action"] = details["fault_action"]
                item["fault_fix"] = details["fault_fix"]
                message = str(item.get("message") or "")
                meaning = str(details["fault_meaning"])
                if meaning not in message:
                    item["message"] = f"{message} · {meaning}" if message else meaning
            enriched.append(item)
        return enriched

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
            "unit_types": self.unit_types,
            "hydro_min_temp": self.hydro_min_temp,
            "hydro_max_temp": self.hydro_max_temp,
            "fault_catalog": catalog_as_list(),
            "gateway": stats,
            "units": [
                self.unit_snapshot(device) for _, device in sorted(self.units.items())
            ],
            "events": self._enrich_events(self.hub.snapshot_events()),
            "frames": self.hub.snapshot_frames(),
        }
