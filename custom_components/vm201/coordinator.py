"""Coordinator and independent name refresh handling for VM201."""

from __future__ import annotations

import logging
from asyncio import Lock
from collections.abc import Awaitable
from dataclasses import replace
from datetime import timedelta
from typing import Any, TypeVar

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_SCAN_INTERVAL
from homeassistant.core import HomeAssistant, callback
from homeassistant.exceptions import ConfigEntryAuthFailed, HomeAssistantError
from homeassistant.helpers.storage import Store
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import (
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    NAME_REFRESH_INTERVAL,
    STORE_VERSION,
)
from .pyvm201 import (
    TimerProgram,
    Vm201AuthError,
    Vm201Client,
    Vm201ConnectionError,
    Vm201Data,
    Vm201Names,
    Vm201ParseError,
)

_LOGGER = logging.getLogger(__name__)
_CommandResult = TypeVar("_CommandResult")


class Vm201Coordinator(DataUpdateCoordinator[Vm201Data]):
    """Poll live state and refresh channel labels independently."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: Vm201Client,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN} ({entry.entry_id})",
            update_interval=timedelta(
                seconds=entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
            ),
        )
        self.entry = entry
        self.client = client
        self._name_lock = Lock()
        self._store: Store[dict[str, Any]] = Store(
            hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}.names"
        )
        self._legacy_store: Store[dict[str, Any]] = Store(
            hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self.data = Vm201Data()

    async def async_load_cached_names(self) -> bool:
        """Load last-known valid names before the first online refresh."""
        stored = await self._store.async_load()
        legacy = await self._legacy_store.async_load()
        names_data = stored.get("names") if isinstance(stored, dict) else None
        if (
            not isinstance(names_data, dict)
            and isinstance(legacy, dict)
            and isinstance(legacy.get("output_names"), dict)
        ):
            names_data = {
                "outputs": [
                    str(legacy["output_names"].get(str(index), f"Relay {index + 1}"))
                    for index in range(8)
                ],
                "input_name": str(legacy.get("input_name", "Input")),
            }
        has_valid_names = False
        if isinstance(names_data, dict):
            try:
                self.data = self.data.with_names(Vm201Names.from_dict(names_data))
                has_valid_names = True
            except (TypeError, ValueError):
                _LOGGER.warning("Ignoring invalid cached VM201 names")
        if isinstance(legacy, dict) and isinstance(legacy.get("timers"), dict):
            programs: list[TimerProgram] = []
            for raw_timer in legacy["timers"].values():
                if not isinstance(raw_timer, dict):
                    continue
                try:
                    program = TimerProgram.from_dict(raw_timer)
                except (KeyError, TypeError, ValueError):
                    _LOGGER.warning("Ignoring invalid persisted VM201 timer slot")
                    continue
                if 1 <= program.slot <= 28:
                    programs.append(program)
            self.data = replace(
                self.data, timer_programs=tuple(sorted(programs, key=lambda p: p.slot))
            )
        return has_valid_names

    async def _async_update_data(self) -> Vm201Data:
        try:
            fetched = await self.client.async_fetch_data(self.data.names)
            return replace(
                self.data,
                outputs=fetched.outputs,
                input_channel=fetched.input_channel,
            )
        except Vm201AuthError as err:
            raise ConfigEntryAuthFailed from err
        except (Vm201ConnectionError, Vm201ParseError) as err:
            raise UpdateFailed(str(err)) from err

    async def async_refresh_names(self, *, report_error: bool = False) -> bool:
        """Fetch, validate, cache, and atomically publish a complete name map."""
        async with self._name_lock:
            try:
                names = await self.client.async_fetch_names()
            except Vm201AuthError as err:
                if report_error:
                    raise ConfigEntryAuthFailed from err
                _LOGGER.error("VM201 name refresh failed authentication")
                return False
            except (Vm201ConnectionError, Vm201ParseError) as err:
                if report_error:
                    raise UpdateFailed(str(err)) from err
                _LOGGER.warning(
                    "VM201 name refresh failed; retaining last valid names: %s", err
                )
                return False

            schedules = self.data.schedules
            try:
                schedules = await self.client.async_fetch_schedules(names)
            except Vm201AuthError as err:
                if report_error:
                    raise ConfigEntryAuthFailed from err
                _LOGGER.error("VM201 timer refresh failed authentication")
                return False
            except (Vm201ConnectionError, Vm201ParseError) as err:
                _LOGGER.warning(
                    "VM201 timer refresh failed; retaining last valid schedules: %s",
                    err,
                )
            if names == self.data.names and schedules == self.data.schedules:
                await self._store.async_save({"names": names.as_dict()})
                return True
            self.async_set_updated_data(
                replace(self.data, names=names, schedules=schedules)
            )
            await self._store.async_save({"names": names.as_dict()})
            return True

    @callback
    def async_periodic_name_refresh(self, _now: Any) -> None:
        """Coalesce periodic name refresh with manual and overlapping refreshes."""
        self.hass.async_create_task(
            self.async_refresh_names(),
            name=f"{DOMAIN} periodic name refresh",
        )

    async def async_set_output(self, channel: int, enabled: bool) -> None:
        updated = await self._async_command(
            self.client.async_set_output(channel, enabled)
        )
        self.async_set_updated_data(
            replace(
                self.data,
                outputs=updated.outputs,
                input_channel=updated.input_channel,
            )
        )

    async def async_set_channel_timer(self, channel: int, enabled: bool) -> None:
        updated = await self._async_command(
            self.client.async_set_channel_timer(channel, enabled)
        )
        self.async_set_updated_data(
            replace(
                self.data,
                outputs=updated.outputs,
                input_channel=updated.input_channel,
            )
        )

    async def async_set_timer(self, timer: TimerProgram) -> None:
        await self._async_command(self.client.async_set_timer(timer))
        programs = {program.slot: program for program in self.data.timer_programs}
        programs[timer.slot] = timer
        updated = tuple(programs[slot] for slot in sorted(programs))
        self.async_set_updated_data(replace(self.data, timer_programs=updated))
        await self._legacy_store.async_save(
            {"timers": {str(program.slot): program.as_dict() for program in updated}}
        )
        await self.async_refresh_names()

    async def async_clear_timer(self, slot: int) -> None:
        await self._async_command(self.client.async_clear_timer(slot))
        updated = tuple(
            program for program in self.data.timer_programs if program.slot != slot
        )
        self.async_set_updated_data(replace(self.data, timer_programs=updated))
        await self._legacy_store.async_save(
            {"timers": {str(program.slot): program.as_dict() for program in updated}}
        )
        await self.async_refresh_names()

    @staticmethod
    async def _async_command(
        awaitable: Awaitable[_CommandResult],
    ) -> _CommandResult:
        try:
            return await awaitable
        except Vm201AuthError as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_auth_failed",
            ) from err
        except (Vm201ConnectionError, Vm201ParseError) as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="command_failed",
                translation_placeholders={"error": str(err)},
            ) from err


NAME_REFRESH_DELTA = timedelta(minutes=NAME_REFRESH_INTERVAL)
