"""Velleman VM201 integration for Home Assistant."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, ServiceCall, ServiceResponse, SupportsResponse
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .pyvm201 import NtpSettings, TimerAction, TimerProgram, PulseUnit, ScheduleMask

from .const import DOMAIN, PLATFORMS
from .coordinator import Vm201Coordinator

type Vm201ConfigEntry = ConfigEntry[Vm201Coordinator]

SERVICE_PULSE = "pulse_channel"
SERVICE_SET_TIMER = "set_timer"
SERVICE_CLEAR_TIMER = "clear_timer"
SERVICE_RENAME = "rename_channels"
SERVICE_NTP = "configure_ntp"
SERVICE_EXPORT = "export_backup"
SERVICE_IMPORT = "import_backup"


async def async_setup(hass: HomeAssistant, config: dict[str, Any]) -> bool:
    """Set up the VM201 integration services."""
    hass.data.setdefault(DOMAIN, {})
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: Vm201ConfigEntry
) -> bool:
    """Set up VM201 from a config entry."""
    coordinator = Vm201Coordinator(hass, entry)
    entry.runtime_data = coordinator
    await coordinator.async_start()
    hass.data[DOMAIN][entry.entry_id] = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await _async_register_services(hass)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: Vm201ConfigEntry
) -> bool:
    """Unload a VM201 config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        await entry.runtime_data.async_stop()
        hass.data[DOMAIN].pop(entry.entry_id, None)
        if not hass.data[DOMAIN]:
            for service in (
                SERVICE_PULSE,
                SERVICE_SET_TIMER,
                SERVICE_CLEAR_TIMER,
                SERVICE_RENAME,
                SERVICE_NTP,
                SERVICE_EXPORT,
                SERVICE_IMPORT,
            ):
                hass.services.async_remove(DOMAIN, service)
    return unloaded


def _coordinators(hass: HomeAssistant) -> list[Vm201Coordinator]:
    return [
        value
        for value in hass.data[DOMAIN].values()
        if isinstance(value, Vm201Coordinator)
    ]


def _resolve_coordinator(
    hass: HomeAssistant, call: ServiceCall
) -> Vm201Coordinator:
    coordinators = _coordinators(hass)
    entry_id = call.data.get("entry_id")
    if len(coordinators) == 1 and not entry_id:
        return coordinators[0]
    matches = [item for item in coordinators if item.entry.entry_id == entry_id]
    if len(matches) == 1:
        return matches[0]
    raise HomeAssistantError("Specify entry_id when multiple VM201 devices exist")


async def _async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, SERVICE_PULSE):
        return

    base = {vol.Optional("entry_id"): cv.string}

    async def pulse(call: ServiceCall) -> None:
        coordinator = _resolve_coordinator(hass, call)
        try:
            await coordinator.http.pulse_channel(
                int(call.data["channel"]),
                int(call.data["duration"]),
                str(call.data["unit"]),
            )
        finally:
            await coordinator.async_sync_status()

    async def set_timer(call: ServiceCall) -> None:
        coordinator = _resolve_coordinator(hass, call)
        timer = TimerProgram(
            slot=int(call.data["slot"]),
            channel_index=int(call.data["channel"]) - 1,
            name=str(call.data.get("name", "")),
            enabled=bool(call.data.get("enabled", True)),
            schedule=ScheduleMask(call.data.get("schedule", "every_day")),
            weekday=(
                int(call.data["weekday"])
                if call.data.get("weekday") is not None
                else None
            ),
            hour=int(str(call.data["time"]).split(":", 1)[0]),
            minute=int(str(call.data["time"]).split(":", 1)[1]),
            action=TimerAction(call.data.get("action", "on")),
            pulse_duration=int(call.data.get("pulse_duration", 1)),
            pulse_unit=PulseUnit(call.data.get("pulse_unit", "s")),
        )
        await coordinator.async_set_timer(timer)

    async def clear_timer(call: ServiceCall) -> None:
        await _resolve_coordinator(hass, call).async_clear_timer(
            int(call.data["slot"])
        )

    async def rename(call: ServiceCall) -> None:
        coordinator = _resolve_coordinator(hass, call)
        for index, field in enumerate(f"output_{index}_name" for index in range(1, 9)):
            if field in call.data:
                await coordinator.async_rename_output(index, str(call.data[field]))
        if "input_name" in call.data:
            name = str(call.data["input_name"])
            await coordinator.http.rename_input(name)
            coordinator.state.input_channel.name = name
        await coordinator.async_save()

    async def configure_ntp(call: ServiceCall) -> None:
        coordinator = _resolve_coordinator(hass, call)
        settings = NtpSettings(
            enabled=bool(call.data.get("enabled", True)),
            server=str(call.data["server"]),
            timezone_offset_minutes=int(call.data["timezone_offset_minutes"]),
            dst_enabled=bool(call.data.get("dst_enabled", True)),
        )
        await coordinator.http.configure_ntp(settings)
        coordinator.state.ntp = settings
        await coordinator.async_save()
        await coordinator.async_sync_ntp()

    async def export_backup(call: ServiceCall) -> ServiceResponse:
        return _resolve_coordinator(hass, call).export_data()

    async def import_backup(call: ServiceCall) -> None:
        backup = call.data["backup"]
        if not isinstance(backup, dict):
            raise HomeAssistantError("backup must be a mapping")
        await _resolve_coordinator(hass, call).async_import(backup)

    hass.services.async_register(
        DOMAIN,
        SERVICE_PULSE,
        pulse,
        schema=vol.Schema(
            {
                **base,
                vol.Required("channel"): vol.All(vol.Coerce(int), vol.Range(min=1, max=8)),
                vol.Required("duration"): vol.All(vol.Coerce(int), vol.Range(min=1, max=99)),
                vol.Required("unit"): vol.In(["s", "m", "h"]),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_TIMER,
        set_timer,
        schema=vol.Schema(
            {
                **base,
                vol.Required("slot"): vol.All(vol.Coerce(int), vol.Range(min=1, max=28)),
                vol.Required("channel"): vol.All(vol.Coerce(int), vol.Range(min=1, max=8)),
                vol.Optional("name", default=""): cv.string,
                vol.Optional("enabled", default=True): cv.boolean,
                vol.Optional("schedule", default="every_day"): vol.In(
                    [item.value for item in ScheduleMask]
                ),
                vol.Optional("weekday"): vol.All(
                    vol.Coerce(int), vol.Range(min=0, max=6)
                ),
                vol.Required("time"): cv.time,
                vol.Optional("action", default="on"): vol.In(
                    [item.value for item in TimerAction]
                ),
                vol.Optional("pulse_duration", default=1): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=99)
                ),
                vol.Optional("pulse_unit", default="s"): vol.In(["s", "m", "h"]),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_CLEAR_TIMER,
        clear_timer,
        schema=vol.Schema(
            {
                **base,
                vol.Required("slot"): vol.All(vol.Coerce(int), vol.Range(min=1, max=28)),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_RENAME,
        rename,
        schema=vol.Schema(
            {
                **base,
                **{
                    vol.Optional(f"output_{index}_name"): vol.All(
                        cv.string, vol.Length(max=16)
                    )
                    for index in range(1, 9)
                },
                vol.Optional("input_name"): cv.string,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_NTP,
        configure_ntp,
        schema=vol.Schema(
            {
                **base,
                vol.Optional("enabled", default=True): cv.boolean,
                vol.Required("server"): cv.string,
                vol.Required("timezone_offset_minutes"): vol.All(
                    vol.Coerce(int), vol.Range(min=-720, max=840)
                ),
                vol.Optional("dst_enabled", default=True): cv.boolean,
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_EXPORT,
        export_backup,
        schema=vol.Schema(base),
        supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_IMPORT,
        import_backup,
        schema=vol.Schema({**base, vol.Required("backup"): dict}),
    )

