"""Diagnostics support for ZhongHong B17 LAN."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import DOMAIN
from .runtime import ZhongHongRuntime

TO_REDACT = {"unique_id"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return sanitized diagnostics for a config entry."""
    runtime: ZhongHongRuntime = hass.data[DOMAIN][entry.entry_id]
    snapshot = runtime.snapshot()
    return {
        "entry": async_redact_data(
            {
                "entry_id": entry.entry_id,
                "title": entry.title,
                "data": dict(entry.data),
                "options": dict(entry.options),
                "unique_id": entry.unique_id,
            },
            TO_REDACT,
        ),
        "gateway": snapshot["gateway"],
        "units": snapshot["units"],
        "events": snapshot["events"],
        "recent_raw_frames": snapshot["frames"],
        "fault_mapping": snapshot["fault_mapping"],
    }
