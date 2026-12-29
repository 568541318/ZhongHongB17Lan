"""Config flow and options flow for ZhongHong B17 LAN."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PORT
from homeassistant.core import callback
from homeassistant.helpers.selector import (
    BooleanSelector,
    NumberSelector,
    NumberSelectorConfig,
    NumberSelectorMode,
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .const import (
    CONF_ENABLE_ASCII_FAULT_QUERY,
    CONF_ENABLE_PANEL,
    CONF_FAULT_MAPPING,
    CONF_GATEWAY_ADDRESS,
    CONF_SCAN_INTERVAL,
    DEFAULT_ENABLE_ASCII_FAULT_QUERY,
    DEFAULT_ENABLE_PANEL,
    DEFAULT_GATEWAY_ADDRESS,
    DEFAULT_PORT,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .faults import parse_fault_mapping, serialize_fault_mapping
from .zhong_hong_b17_hvac.hub import ZhongHongGateway

_LOGGER = logging.getLogger(__name__)


def _validate_gateway(host: str, port: int, gw_addr: int) -> list[tuple[int, int]]:
    hub = ZhongHongGateway(host, port, gw_addr)
    try:
        if not hub.open_socket():
            raise ConnectionError("cannot_connect")
        devices = hub.discovery_ac()
        if not devices:
            raise ValueError("no_devices_found")
        return devices
    finally:
        hub.stop_listen()


class ZhongHongConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for ZhongHong B17 LAN."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            port = int(user_input[CONF_PORT])
            gw_addr = int(user_input[CONF_GATEWAY_ADDRESS])
            await self.async_set_unique_id(f"{host}:{port}:{gw_addr}")
            self._abort_if_unique_id_configured()
            try:
                devices = await self.hass.async_add_executor_job(
                    _validate_gateway, host, port, gw_addr
                )
            except ConnectionError:
                errors["base"] = "cannot_connect"
            except ValueError:
                errors["base"] = "no_devices_found"
            except OSError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error validating ZhongHong gateway")
                errors["base"] = "unknown"
            else:
                return self.async_create_entry(
                    title=f"中弘 B17 ({host})",
                    data={
                        CONF_HOST: host,
                        CONF_PORT: port,
                        CONF_GATEWAY_ADDRESS: gw_addr,
                    },
                    options={
                        CONF_SCAN_INTERVAL: DEFAULT_SCAN_INTERVAL,
                        CONF_ENABLE_ASCII_FAULT_QUERY: DEFAULT_ENABLE_ASCII_FAULT_QUERY,
                        CONF_FAULT_MAPPING: "",
                        CONF_ENABLE_PANEL: DEFAULT_ENABLE_PANEL,
                    },
                    description_placeholders={"count": str(len(devices))},
                )

        schema = vol.Schema(
            {
                vol.Required(CONF_HOST): str,
                vol.Required(CONF_PORT, default=DEFAULT_PORT): int,
                vol.Required(
                    CONF_GATEWAY_ADDRESS, default=DEFAULT_GATEWAY_ADDRESS
                ): int,
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> OptionsFlow:
        return ZhongHongOptionsFlow()


class ZhongHongOptionsFlow(OptionsFlow):
    """Options for polling, experimental fault probe, mapping, and panel."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            mapping_raw = user_input.get(CONF_FAULT_MAPPING, "")
            parsed = parse_fault_mapping(mapping_raw)
            if str(mapping_raw).strip() and not parsed:
                errors[CONF_FAULT_MAPPING] = "invalid_fault_mapping"
            else:
                user_input[CONF_FAULT_MAPPING] = serialize_fault_mapping(parsed)
                user_input[CONF_SCAN_INTERVAL] = int(user_input[CONF_SCAN_INTERVAL])
                return self.async_create_entry(title="", data=user_input)

        options = self.config_entry.options
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): NumberSelector(
                    NumberSelectorConfig(
                        min=0, max=3600, step=1, mode=NumberSelectorMode.BOX
                    )
                ),
                vol.Required(
                    CONF_ENABLE_ASCII_FAULT_QUERY,
                    default=options.get(
                        CONF_ENABLE_ASCII_FAULT_QUERY, DEFAULT_ENABLE_ASCII_FAULT_QUERY
                    ),
                ): BooleanSelector(),
                vol.Optional(
                    CONF_FAULT_MAPPING,
                    default=options.get(CONF_FAULT_MAPPING, ""),
                ): TextSelector(
                    TextSelectorConfig(multiline=True, type=TextSelectorType.TEXT)
                ),
                vol.Required(
                    CONF_ENABLE_PANEL,
                    default=options.get(CONF_ENABLE_PANEL, DEFAULT_ENABLE_PANEL),
                ): BooleanSelector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
