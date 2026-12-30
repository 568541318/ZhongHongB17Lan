"""WebSocket API for the Scheme C VRF management panel."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.components import websocket_api
from homeassistant.core import HomeAssistant, callback

from .climate_caps import (
    HYDRO_FAN_MODE_ERROR,
    HYDRO_HVAC_MODE_ERROR,
    hydro_requested_mode_allowed,
)
from .climate_maps import protocol_fan_from_ha, protocol_mode_from_hvac
from .const import CONF_FAULT_MAPPING, DOMAIN, GATEWAY_OFFLINE_MESSAGE
from .faults import parse_fault_mapping, serialize_fault_mapping
from .runtime import ZhongHongRuntime
from .unit_types import VALID_UNIT_TYPES, normalize_unit_type

WS_PREFIX = DOMAIN


def _get_runtime(hass: HomeAssistant, entry_id: str | None) -> ZhongHongRuntime | None:
    entries = {
        key: value
        for key, value in hass.data.get(DOMAIN, {}).items()
        if isinstance(value, ZhongHongRuntime)
    }
    if entry_id:
        return entries.get(entry_id)
    if not entries:
        return None
    return next(iter(entries.values()))


@callback
def async_register_websocket_api(hass: HomeAssistant) -> None:
    """Register websocket commands once."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("websocket_registered"):
        return
    websocket_api.async_register_command(hass, ws_snapshot)
    websocket_api.async_register_command(hass, ws_subscribe)
    websocket_api.async_register_command(hass, ws_refresh)
    websocket_api.async_register_command(hass, ws_rescan)
    websocket_api.async_register_command(hass, ws_batch_control)
    websocket_api.async_register_command(hass, ws_save_fault_mapping)
    websocket_api.async_register_command(hass, ws_query_ascii_faults)
    websocket_api.async_register_command(hass, ws_set_unit_type)
    domain_data["websocket_registered"] = True


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{WS_PREFIX}/snapshot",
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_snapshot(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    runtime = _get_runtime(hass, msg.get("entry_id"))
    if runtime is None:
        connection.send_error(msg["id"], "not_found", "Integration is not loaded")
        return
    connection.send_result(msg["id"], runtime.snapshot())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{WS_PREFIX}/subscribe",
        vol.Optional("entry_id"): str,
    }
)
@callback
def ws_subscribe(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    runtime = _get_runtime(hass, msg.get("entry_id"))
    if runtime is None:
        connection.send_error(msg["id"], "not_found", "Integration is not loaded")
        return

    @callback
    def _forward() -> None:
        connection.send_message(
            websocket_api.event_message(msg["id"], runtime.snapshot())
        )

    connection.subscriptions[msg["id"]] = runtime.async_add_listener(_forward)
    connection.send_result(msg["id"])
    _forward()


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{WS_PREFIX}/refresh",
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_refresh(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    runtime = _get_runtime(hass, msg.get("entry_id"))
    if runtime is None:
        connection.send_error(msg["id"], "not_found", "Integration is not loaded")
        return
    await runtime.async_refresh()
    connection.send_result(msg["id"], runtime.snapshot())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{WS_PREFIX}/rescan",
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_rescan(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    runtime = _get_runtime(hass, msg.get("entry_id"))
    if runtime is None:
        connection.send_error(msg["id"], "not_found", "Integration is not loaded")
        return
    await runtime.async_rescan()
    connection.send_result(msg["id"], runtime.snapshot())


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{WS_PREFIX}/batch_control",
        vol.Optional("entry_id"): str,
        vol.Required("action"): vol.In(["all_on", "all_off", "set_selected", "unit"]),
        vol.Optional("units"): [
            {
                vol.Required("addr_out"): int,
                vol.Required("addr_in"): int,
            }
        ],
        vol.Optional("hvac_mode"): str,
        vol.Optional("temperature"): vol.Coerce(float),
        vol.Optional("fan_mode"): str,
        vol.Optional("turn_on"): bool,
        vol.Optional("addr_out"): int,
        vol.Optional("addr_in"): int,
        vol.Optional("skip_hydro"): bool,
    }
)
@websocket_api.async_response
async def ws_batch_control(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    runtime = _get_runtime(hass, msg.get("entry_id"))
    if runtime is None:
        connection.send_error(msg["id"], "not_found", "Integration is not loaded")
        return

    action = msg["action"]
    targets = []
    explicitly_selected = False
    if action in ("all_on", "all_off"):
        targets = list(runtime.units.values())
    elif action == "unit":
        device = runtime.units.get((msg.get("addr_out"), msg.get("addr_in")))
        if device is None:
            connection.send_error(msg["id"], "not_found", "Indoor unit not found")
            return
        targets = [device]
        explicitly_selected = True
        if runtime.is_hydro_unit(device):
            requested_mode = msg.get("hvac_mode")
            if requested_mode is not None and not hydro_requested_mode_allowed(
                requested_mode
            ):
                connection.send_error(msg["id"], "invalid_mode", HYDRO_HVAC_MODE_ERROR)
                return
            if msg.get("fan_mode"):
                connection.send_error(
                    msg["id"], "invalid_fan_mode", HYDRO_FAN_MODE_ERROR
                )
                return
    else:
        explicitly_selected = True
        for item in msg.get("units") or []:
            device = runtime.units.get((item["addr_out"], item["addr_in"]))
            if device is not None:
                targets.append(device)

    skip_hydro = bool(msg.get("skip_hydro", True))
    requested = list(targets)
    targets = runtime.filter_batch_targets(
        targets,
        hvac_mode=msg.get("hvac_mode"),
        explicitly_selected=explicitly_selected,
        skip_hydro=skip_hydro,
    )
    skipped_hydro = [
        {
            "addr_out": device.addr_out,
            "addr_in": device.addr_in,
            "address": f"{device.addr_out:02d}-{device.addr_in:02d}",
        }
        for device in requested
        if device not in targets and runtime.is_hydro_unit(device)
    ]

    if not targets:
        result = runtime.snapshot()
        result["skipped_hydro"] = skipped_hydro
        connection.send_result(msg["id"], result)
        return

    if not runtime.hub.connected:
        connection.send_error(msg["id"], "gateway_offline", GATEWAY_OFFLINE_MESSAGE)
        return

    def _apply() -> bool:
        ok = True
        for device in targets:
            hydro = runtime.is_hydro_unit(device)
            if action == "all_on" or msg.get("turn_on") is True:
                ok = device.turn_on() and ok
                if hydro and device.current_operation != "HEAT":
                    ok = device.set_operation_mode("HEAT") and ok
            elif action == "all_off" or msg.get("turn_on") is False:
                ok = device.turn_off() and ok
            mode = msg.get("hvac_mode")
            if mode and str(mode).lower() != "off":
                protocol_mode = protocol_mode_from_hvac(str(mode))
                if protocol_mode is None:
                    continue
                if hydro and protocol_mode != "HEAT":
                    continue
                if not device.is_on:
                    ok = device.turn_on() and ok
                ok = device.set_operation_mode(protocol_mode) and ok
            if msg.get("temperature") is not None:
                ok = device.set_temperature(msg["temperature"]) and ok
            fan_mode = msg.get("fan_mode")
            if fan_mode and not hydro:
                protocol_fan = protocol_fan_from_ha(str(fan_mode))
                if protocol_fan is not None:
                    ok = device.set_fan_mode(protocol_fan) and ok
        return ok

    sent = await hass.async_add_executor_job(_apply)
    if not sent or not runtime.hub.connected:
        connection.send_error(msg["id"], "gateway_offline", GATEWAY_OFFLINE_MESSAGE)
        return
    await runtime.async_refresh()
    result = runtime.snapshot()
    result["skipped_hydro"] = skipped_hydro
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{WS_PREFIX}/save_fault_mapping",
        vol.Optional("entry_id"): str,
        vol.Required("mapping"): vol.Any(str, dict),
    }
)
@websocket_api.async_response
async def ws_save_fault_mapping(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    runtime = _get_runtime(hass, msg.get("entry_id"))
    if runtime is None:
        connection.send_error(msg["id"], "not_found", "Integration is not loaded")
        return
    parsed = parse_fault_mapping(msg["mapping"])
    options = dict(runtime.entry.options)
    options[CONF_FAULT_MAPPING] = serialize_fault_mapping(parsed)
    hass.config_entries.async_update_entry(runtime.entry, options=options)
    connection.send_result(msg["id"], {"fault_mapping": options[CONF_FAULT_MAPPING]})


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{WS_PREFIX}/query_ascii_faults",
        vol.Optional("entry_id"): str,
    }
)
@websocket_api.async_response
async def ws_query_ascii_faults(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    runtime = _get_runtime(hass, msg.get("entry_id"))
    if runtime is None:
        connection.send_error(msg["id"], "not_found", "Integration is not loaded")
        return
    result = await runtime.async_query_ascii_faults_once()
    connection.send_result(msg["id"], result)


@websocket_api.websocket_command(
    {
        vol.Required("type"): f"{WS_PREFIX}/set_unit_type",
        vol.Optional("entry_id"): str,
        vol.Required("addr_out"): int,
        vol.Required("addr_in"): int,
        vol.Required("unit_type"): vol.In(list(VALID_UNIT_TYPES)),
    }
)
@websocket_api.async_response
async def ws_set_unit_type(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    runtime = _get_runtime(hass, msg.get("entry_id"))
    if runtime is None:
        connection.send_error(msg["id"], "not_found", "Integration is not loaded")
        return
    device = runtime.units.get((msg["addr_out"], msg["addr_in"]))
    if device is None:
        connection.send_error(msg["id"], "not_found", "Indoor unit not found")
        return
    stored = runtime.set_unit_type(
        msg["addr_out"], msg["addr_in"], normalize_unit_type(msg["unit_type"])
    )
    connection.send_result(
        msg["id"], {"unit_types": stored, "snapshot": runtime.snapshot()}
    )
