"""Register the optional Scheme C VRF management panel."""

from __future__ import annotations

import logging
from pathlib import Path

from homeassistant.components.frontend import (
    async_register_built_in_panel,
    async_remove_panel,
)
from homeassistant.components.http import StaticPathConfig
from homeassistant.core import HomeAssistant

from .const import (
    DOMAIN,
    PANEL_ELEMENT,
    PANEL_ICON,
    PANEL_JS_PATH,
    PANEL_TITLE,
    PANEL_URL_PATH,
    versioned_panel_js_url,
)

_LOGGER = logging.getLogger(__name__)


async def async_register_panel(hass: HomeAssistant) -> None:
    """Serve the bundled ES module and register the sidebar panel."""
    domain_data = hass.data.setdefault(DOMAIN, {})
    if domain_data.get("panel_registered"):
        return

    panel_js = Path(__file__).parent / "frontend" / "zhonghong-vrf-panel.js"
    try:
        await hass.http.async_register_static_paths(
            [StaticPathConfig(PANEL_JS_PATH, str(panel_js), cache_headers=False)]
        )
    except RuntimeError:
        _LOGGER.debug("Static path %s already registered", PANEL_JS_PATH)

    panel_url = versioned_panel_js_url()
    try:
        async_register_built_in_panel(
            hass,
            component_name="custom",
            sidebar_title=PANEL_TITLE,
            sidebar_icon=PANEL_ICON,
            frontend_url_path=PANEL_URL_PATH,
            require_admin=False,
            config={
                "_panel_custom": {
                    "name": PANEL_ELEMENT,
                    "embed_iframe": False,
                    "trust_external": False,
                    "js_url": panel_url,
                    "module_url": panel_url,
                }
            },
        )
    except ValueError:
        _LOGGER.debug("Panel %s already registered", PANEL_URL_PATH)

    domain_data["panel_registered"] = True
    _LOGGER.info("Registered ZhongHong VRF panel at /%s", PANEL_URL_PATH)


def async_unregister_panel(hass: HomeAssistant) -> None:
    """Remove the sidebar panel if this integration registered it."""
    domain_data = hass.data.get(DOMAIN, {})
    if not domain_data.get("panel_registered"):
        return
    async_remove_panel(hass, PANEL_URL_PATH)
    domain_data["panel_registered"] = False
