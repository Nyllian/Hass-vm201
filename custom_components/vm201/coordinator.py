"""State coordinator for the VM201 integration."""

from __future__ import annotations

from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.storage import Store

from .pyvm201 import (
    NtpSettings,
    TimerProgram,
    Vm201HttpClient,
    Vm201State,
    Vm201TcpClient,
)

from .const import (
    CONF_HTTP_PORT,
    CONF_TCP_PORT,
    DOMAIN,
    EVENT_CHANNEL_NAME_CHANGED,
    EVENT_STATE_CHANGED,
    STORE_VERSION,
)


class Vm201Coordinator:
    """Coordinate live TCP state and persisted configuration."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        self.hass = hass
        self.entry = entry
        self.state = Vm201State()
        self._store: Store[dict[str, Any]] = Store(
            hass, STORE_VERSION, f"{DOMAIN}.{entry.entry_id}"
        )
        self._listeners: set[Any] = set()
        data = entry.data
        options = entry.options
        self.http = Vm201HttpClient(
            data["host"],
            options.get(CONF_HTTP_PORT, data.get(CONF_HTTP_PORT, 80)),
            data.get("username", ""),
            data.get("password", ""),
        )
        self.tcp = Vm201TcpClient(
            data["host"],
            options.get(CONF_TCP_PORT, data.get(CONF_TCP_PORT, 9760)),
            data.get("username", ""),
            data.get("password", ""),
            on_state=self._on_state,
            on_connection=self._on_connection,
        )
        self.tcp.state = self.state

    async def async_start(self) -> None:
        await self.async_load()
        self.tcp.state = self.state
        self.hass.async_create_task(self.tcp.run_forever(), eager_start=True)

    async def async_stop(self) -> None:
        await self.tcp.close()
        await self.http.close()

    @callback
    def async_add_listener(self, listener: Any) -> Any:
        self._listeners.add(listener)

        @callback
        def remove() -> None:
            self._listeners.discard(listener)

        return remove

    @callback
    def _notify_listeners(self) -> None:
        for listener in tuple(self._listeners):
            listener()

    async def _on_state(
        self, state: Vm201State, event: dict[str, object]
    ) -> None:
        self.state = state
        event_name = str(event["event"])
        if event_name == EVENT_CHANNEL_NAME_CHANGED:
            self.hass.bus.async_fire(event_name, dict(event))
            await self.async_save()
        elif event_name == EVENT_STATE_CHANGED:
            self.hass.bus.async_fire(event_name, dict(event))
        self._notify_listeners()

    async def _on_connection(self, connected: bool) -> None:
        self.state.connected = connected
        self._notify_listeners()

    async def async_load(self) -> None:
        stored = await self._store.async_load()
        if not stored:
            return
        names = stored.get("output_names", {})
        display_names = stored.get("output_display_names", {})
        for index, output in enumerate(self.state.outputs):
            output.name = str(names.get(str(index), output.name))
            output.display_name = str(display_names.get(str(index), ""))
        self.state.input_channel.name = str(
            stored.get("input_name", self.state.input_channel.name)
        )
        timers = stored.get("timers", {})
        self.state.timers = {
            int(slot): TimerProgram.from_dict(timer)
            for slot, timer in timers.items()
            if isinstance(timer, dict)
        }
        ntp = stored.get("ntp")
        if isinstance(ntp, dict):
            self.state.ntp = NtpSettings.from_dict(ntp)

    async def async_save(self) -> None:
        await self._store.async_save(self.export_data())

    def export_data(self) -> dict[str, Any]:
        return {
            "output_names": {
                str(index): output.name for index, output in enumerate(self.state.outputs)
            },
            "output_display_names": {
                str(index): output.display_name
                for index, output in enumerate(self.state.outputs)
            },
            "input_name": self.state.input_channel.name,
            "timers": {
                str(slot): timer.as_dict() for slot, timer in self.state.timers.items()
            },
            "ntp": self.state.ntp.as_dict(),
        }

    async def async_import(self, data: dict[str, Any]) -> None:
        names = data.get("output_names", {})
        display_names = data.get("output_display_names", {})
        if not isinstance(names, dict) or not isinstance(display_names, dict):
            raise ValueError("backup output name fields must be objects")
        for index, output in enumerate(self.state.outputs):
            if str(index) in names:
                output.name = str(names[str(index)])[:16]
            if str(index) in display_names:
                output.display_name = str(display_names[str(index)])
        if "input_name" in data:
            self.state.input_channel.name = str(data["input_name"])
        timers = data.get("timers")
        if not isinstance(timers, dict):
            raise ValueError("backup timers field must be an object")
        imported: dict[int, TimerProgram] = {}
        for raw_slot, raw_timer in timers.items():
            if not isinstance(raw_timer, dict):
                raise ValueError("each timer in a backup must be an object")
            timer = TimerProgram.from_dict(raw_timer)
            if timer.slot not in range(1, 29):
                raise ValueError("timer slots in a backup must be between 1 and 28")
            imported[int(raw_slot)] = timer
        ntp = data.get("ntp")
        if not isinstance(ntp, dict):
            raise ValueError("backup ntp field must be an object")
        self.state.timers = imported
        self.state.ntp = NtpSettings.from_dict(ntp)
        await self.async_save()
        self._notify_listeners()

    async def async_sync_status(self) -> None:
        await self.tcp.request_status()

    async def async_sync_ntp(self) -> None:
        await self.http.sync_ntp()
        self.state.ntp = replace(
            self.state.ntp, last_synced_iso=datetime.now(UTC).isoformat()
        )
        await self.async_save()
        self._notify_listeners()

    async def async_set_timer(self, timer: TimerProgram) -> None:
        await self.http.set_timer(timer)
        self.state.timers[timer.slot] = timer
        await self.async_save()
        self._notify_listeners()

    async def async_clear_timer(self, slot: int) -> None:
        await self.http.clear_timer(slot)
        self.state.timers.pop(slot, None)
        await self.async_save()
        self._notify_listeners()

    async def async_rename_output(self, index: int, name: str) -> None:
        cleaned = "".join(char for char in name if 0x20 <= ord(char) <= 0x7E)[:16]
        await self.http.rename_channel(1 << index, cleaned)
        self.state.outputs[index].name = cleaned
        await self.async_save()
        self._notify_listeners()

