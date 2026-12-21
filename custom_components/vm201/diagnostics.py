"""Diagnostics for VM201."""

from __future__ import annotations

from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .coordinator import Vm201Coordinator


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostic data without credentials or private field values."""
    coordinator: Vm201Coordinator = entry.runtime_data.coordinator
    return {
        "entry_id": entry.entry_id,
        "host": entry.data.get("host"),
        "http_port": entry.data.get("http_port", 80),
        "state": {
            "available": coordinator.last_update_success,
            "name_count": len(coordinator.data.names.outputs),
            "output_count": len(coordinator.data.outputs),
            "schedule_count": len(coordinator.data.schedules),
        },
    }
