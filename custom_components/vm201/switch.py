"""Relay and timer switches for VM201."""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import Vm201Coordinator
from .entity import Vm201Entity
from .pyvm201 import TimerProgram


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator: Vm201Coordinator = entry.runtime_data.coordinator
    async_add_entities(
        [
            *(
                entity
                for index in range(8)
                for entity in (
                    Vm201RelaySwitch(coordinator, index),
                    Vm201ChannelTimerSwitch(coordinator, index),
                )
            ),
            *(Vm201TimerSlotSwitch(coordinator, slot) for slot in range(1, 29)),
        ]
    )


class Vm201RelaySwitch(Vm201Entity, SwitchEntity):
    """Represent one physical VM201 relay."""

    def __init__(self, coordinator: Vm201Coordinator, index: int) -> None:
        super().__init__(coordinator)
        self._index = index
        self._attr_unique_id = f"{coordinator.entry.entry_id}_relay_{index + 1}"

    @property
    def name(self) -> str:
        return self.coordinator.data.names.outputs[self._index]

    @property
    def original_name(self) -> str:
        return self.name

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.outputs[self._index].is_on

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        schedules = self.coordinator.data.schedules_for_channel(self._index)
        return {
            "channel": self._index + 1,
            "timer_running": self.coordinator.data.outputs[self._index].timer_running,
            "schedules": [schedule.as_dict() for schedule in schedules],
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_output(self._index + 1, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_output(self._index + 1, False)


class Vm201ChannelTimerSwitch(Vm201Entity, SwitchEntity):
    """Enable or pause timer execution for one relay channel."""

    def __init__(self, coordinator: Vm201Coordinator, index: int) -> None:
        super().__init__(coordinator)
        self._index = index
        self._attr_unique_id = f"{coordinator.entry.entry_id}_channel_timer_{index + 1}"

    @property
    def name(self) -> str:
        return f"{self.coordinator.data.names.outputs[self._index]} timer"

    @property
    def original_name(self) -> str:
        return self.name

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.outputs[self._index].timer_running

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "channel": self._index + 1,
            "schedules": [
                schedule.as_dict()
                for schedule in self.coordinator.data.schedules_for_channel(self._index)
            ],
        }

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_channel_timer(self._index + 1, True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_set_channel_timer(self._index + 1, False)


class Vm201TimerSlotSwitch(Vm201Entity, SwitchEntity):
    """Retain control of persisted v0.1 timer slots."""

    def __init__(self, coordinator: Vm201Coordinator, slot: int) -> None:
        super().__init__(coordinator)
        self._slot = slot
        self._attr_unique_id = f"{coordinator.entry.entry_id}_timer_slot_{slot:02d}"
        self._attr_entity_registry_enabled_default = self._program is not None

    @property
    def _program(self) -> TimerProgram | None:
        return next(
            (
                program
                for program in self.coordinator.data.timer_programs
                if program.slot == self._slot
            ),
            None,
        )

    @property
    def name(self) -> str:
        return (
            self._program.name
            if self._program and self._program.name
            else (f"Timer slot {self._slot:02d}")
        )

    @property
    def is_on(self) -> bool:
        return bool(self._program and self._program.enabled)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return (
            self._program.as_dict()
            if self._program
            else {"slot": self._slot, "empty": True}
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        if self._program is None:
            raise ValueError(f"Timer slot {self._slot} is empty")
        await self.coordinator.async_set_timer(replace(self._program, enabled=True))

    async def async_turn_off(self, **kwargs: Any) -> None:
        if self._program is None:
            raise ValueError(f"Timer slot {self._slot} is empty")
        await self.coordinator.async_set_timer(replace(self._program, enabled=False))
