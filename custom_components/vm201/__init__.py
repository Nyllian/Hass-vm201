"""Velleman VM201 integration for Home Assistant."""

from __future__ import annotations

import logging
from dataclasses import dataclass

import voluptuous as vol
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_USERNAME
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.event import async_track_time_interval

from .const import (
    CONF_HTTP_PORT,
    DEFAULT_HTTP_PORT,
    DOMAIN,
    LEGACY_NAME_UNIQUE_ID_SUFFIXES,
    PLATFORMS,
)
from .coordinator import NAME_REFRESH_DELTA, Vm201Coordinator
from .pyvm201 import (
    TimerAction,
    TimerProgram,
    Vm201Client,
    Vm201ConnectionError,
    Vm201ParseError,
)

_LOGGER = logging.getLogger(__name__)


@dataclass(slots=True)
class Vm201RuntimeData:
    coordinator: Vm201Coordinator


type Vm201ConfigEntry = ConfigEntry[Vm201RuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: Vm201ConfigEntry) -> bool:
    """Set up VM201 with an initial state and complete name map."""
    data = entry.data
    client = Vm201Client(
        async_get_clientsession(hass),
        data[CONF_HOST],
        data.get(CONF_USERNAME, ""),
        data.get(CONF_PASSWORD, ""),
        http_port=data.get(CONF_HTTP_PORT, DEFAULT_HTTP_PORT),
    )
    coordinator = Vm201Coordinator(hass, entry, client)
    has_cached_names = await coordinator.async_load_cached_names()
    names_refreshed = await coordinator.async_refresh_names()
    if not has_cached_names and not names_refreshed:
        raise ConfigEntryNotReady("Unable to obtain a complete VM201 name map")
    try:
        await coordinator.async_config_entry_first_refresh()
    except ConfigEntryNotReady:
        raise
    except (Vm201ConnectionError, Vm201ParseError) as err:
        raise ConfigEntryNotReady(str(err)) from err

    entry.runtime_data = Vm201RuntimeData(coordinator)
    hass.data.setdefault(DOMAIN, {})[entry.entry_id] = coordinator
    entry.async_on_unload(
        async_track_time_interval(
            hass, coordinator.async_periodic_name_refresh, NAME_REFRESH_DELTA
        )
    )
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    await _async_register_services(hass)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: Vm201ConfigEntry) -> bool:
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hass.data[DOMAIN].pop(entry.entry_id, None)
        if not hass.data[DOMAIN]:
            for service in ("pulse_channel", "set_timer", "clear_timer"):
                hass.services.async_remove(DOMAIN, service)
    return unloaded


async def async_migrate_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Remove only positively identified obsolete name entities."""
    if entry.version > 2:
        _LOGGER.error(
            "Cannot migrate VM201 entry from future version %s", entry.version
        )
        return False
    if entry.version == 1:
        registry = er.async_get(hass)
        removed = 0
        for entity_entry in er.async_entries_for_config_entry(registry, entry.entry_id):
            if not entity_entry.unique_id.startswith(entry.entry_id):
                continue
            if any(
                entity_entry.unique_id.endswith(suffix)
                for suffix in LEGACY_NAME_UNIQUE_ID_SUFFIXES
            ):
                registry.async_remove(entity_entry.entity_id)
                removed += 1
        data = dict(entry.data)
        data.pop("tcp_port", None)
        hass.config_entries.async_update_entry(entry, data=data, version=2)
        _LOGGER.info("VM201 migration removed %s obsolete name entities", removed)
    return True


async def _async_update_listener(hass: HomeAssistant, entry: Vm201ConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


def _get_coordinator(hass: HomeAssistant, entry_id: str | None) -> Vm201Coordinator:
    coordinators: dict[str, Vm201Coordinator] = hass.data.get(DOMAIN, {})
    if entry_id and entry_id in coordinators:
        return coordinators[entry_id]
    if len(coordinators) == 1 and not entry_id:
        return next(iter(coordinators.values()))
    raise HomeAssistantError("entry_id is required when multiple VM201 devices exist")


async def _async_register_services(hass: HomeAssistant) -> None:
    if hass.services.has_service(DOMAIN, "pulse_channel"):
        return

    async def pulse_channel(call: ServiceCall) -> None:
        coordinator = _get_coordinator(hass, call.data.get("entry_id"))
        await coordinator.async_pulse_channel(
            int(call.data["channel"]),
            int(call.data["duration"]),
            str(call.data["unit"]),
        )

    async def set_timer(call: ServiceCall) -> None:
        time_value = str(call.data["time"])
        hour, minute = (int(part) for part in time_value.split(":")[:2])
        await _get_coordinator(hass, call.data.get("entry_id")).async_set_timer(
            TimerProgram(
                slot=int(call.data["slot"]),
                channel_index=int(call.data["channel"]) - 1,
                name=str(call.data.get("name", "")),
                enabled=bool(call.data.get("enabled", True)),
                schedule=str(call.data.get("schedule", "every_day")),
                weekday=(
                    int(call.data["weekday"])
                    if call.data.get("weekday") is not None
                    else None
                ),
                hour=hour,
                minute=minute,
                action=TimerAction(str(call.data.get("action", "on"))),
                pulse_duration=int(call.data.get("pulse_duration", 1)),
                pulse_unit=str(call.data.get("pulse_unit", "s")),
            )
        )

    async def clear_timer(call: ServiceCall) -> None:
        await _get_coordinator(hass, call.data.get("entry_id")).async_clear_timer(
            int(call.data["slot"])
        )

    hass.services.async_register(
        DOMAIN,
        "pulse_channel",
        pulse_channel,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): str,
                vol.Required("channel"): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=8)
                ),
                vol.Required("duration"): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=99)
                ),
                vol.Required("unit"): vol.In(["s", "m", "h"]),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "set_timer",
        set_timer,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): str,
                vol.Required("slot"): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=28)
                ),
                vol.Required("channel"): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=8)
                ),
                vol.Optional("name", default=""): str,
                vol.Optional("enabled", default=True): cv.boolean,
                vol.Optional("schedule", default="every_day"): vol.In(
                    [
                        "day",
                        "weekend",
                        "working_days",
                        "every_day",
                        "except_sunday",
                    ]
                ),
                vol.Optional("weekday"): vol.All(
                    vol.Coerce(int), vol.Range(min=0, max=6)
                ),
                vol.Required("time"): cv.time,
                vol.Optional("action", default="on"): vol.In(["on", "off", "pulse"]),
                vol.Optional("pulse_duration", default=1): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=99)
                ),
                vol.Optional("pulse_unit", default="s"): vol.In(["s", "m", "h"]),
            }
        ),
    )
    hass.services.async_register(
        DOMAIN,
        "clear_timer",
        clear_timer,
        schema=vol.Schema(
            {
                vol.Optional("entry_id"): str,
                vol.Required("slot"): vol.All(
                    vol.Coerce(int), vol.Range(min=1, max=28)
                ),
            }
        ),
    )
