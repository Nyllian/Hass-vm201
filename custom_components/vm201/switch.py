"""Switch entities for VM201 relays and timers."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .pyvm201 import TimerProgram

from .coordinator import Vm201Coordinator
from .entity import Vm201Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[Vm201Coordinator],
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[Vm201Entity] = []
    for index in range(8):
        entities.extend(
            (
                Vm201RelaySwitch(coordinator, index),
                Vm201ChannelTimerSwitch(coordinator, index),
            )
        )
    entities.extend(Vm201TimerSlotSwitch(coordinator, slot) for slot in range(1, 29))
    async_add_entities(entities)


class Vm201RelaySwitch(Vm201Entity, SwitchEntity):
    """Represent one physical relay."""

    def __init__(self, coordinator: Vm201Coordinator, index: int) -> None:
        super().__init__(coordinator)
        self.index = index
        self._attr_unique_id = f"{coordinator.entry.entry_id}_relay_{index + 1}"
        self._attr_name = f"Relay {index + 1}"

    @property
    def is_on(self) -> bool:
        return self.coordinator.state.outputs[self.index].is_on

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        output = self.coordinator.state.outputs[self.index]
        return {
            "channel_index": self.index,
            "hardware_name": output.name,
            "timer_running": output.timer_running,
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.http.set_output(self.index + 1, True)
        await self.coordinator.async_sync_status()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.http.set_output(self.index + 1, False)
        await self.coordinator.async_sync_status()


class Vm201ChannelTimerSwitch(Vm201Entity, SwitchEntity):
    """Enable or pause timer execution for one output."""

    def __init__(self, coordinator: Vm201Coordinator, index: int) -> None:
        super().__init__(coordinator)
        self.index = index
        self._attr_unique_id = (
            f"{coordinator.entry.entry_id}_channel_timer_{index + 1}"
        )
        self._attr_name = f"Relay {index + 1} timer"

    @property
    def is_on(self) -> bool:
        return self.coordinator.state.outputs[self.index].timer_running

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.http.set_channel_timer(self.index + 1, True)
        await self.coordinator.async_sync_status()

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.http.set_channel_timer(self.index + 1, False)
        await self.coordinator.async_sync_status()


class Vm201TimerSlotSwitch(Vm201Entity, SwitchEntity):
    """Enable or disable a persisted timer slot."""

    def __init__(self, coordinator: Vm201Coordinator, slot: int) -> None:
        super().__init__(coordinator)
        self.slot = slot
        self._attr_unique_id = f"{coordinator.entry.entry_id}_timer_slot_{slot:02d}"
        self._attr_name = f"Timer slot {slot:02d}"
        self._attr_entity_registry_enabled_default = (
            slot in coordinator.state.timers
        )

    @property
    def is_on(self) -> bool:
        timer = self.coordinator.state.timers.get(self.slot)
        return bool(timer and timer.enabled)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        timer = self.coordinator.state.timers.get(self.slot)
        return timer.as_dict() if timer else {"slot": self.slot}

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set_enabled(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set_enabled(False)

    async def _set_enabled(self, enabled: bool) -> None:
        timer = self.coordinator.state.timers.get(self.slot)
        if timer is None:
            raise ValueError(f"Timer slot {self.slot} is empty")
        updated = replace(timer, enabled=enabled)
        await self.coordinator.async_set_timer(updated)

