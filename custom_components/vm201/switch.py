"""Relay and timer switches for VM201."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchDeviceClass, SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import DOMAIN
from .coordinator import Vm201Coordinator
from .entity import Vm201Entity
from .pyvm201 import TimerProgram, TimerSchedule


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

    _attr_device_class = SwitchDeviceClass.SWITCH
    _attr_translation_key = "relay"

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

    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "relay_timer"

    def __init__(self, coordinator: Vm201Coordinator, index: int) -> None:
        super().__init__(coordinator)
        self._index = index
        self._attr_unique_id = f"{coordinator.entry.entry_id}_relay_{index + 1}_timer"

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
    """Expose one raw timer slot while preserving its legacy entity ID."""

    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_entity_registry_enabled_default = False
    _attr_translation_key = "timer_slot"

    def __init__(self, coordinator: Vm201Coordinator, slot: int) -> None:
        super().__init__(coordinator)
        self._slot = slot
        self._attr_unique_id = f"{coordinator.entry.entry_id}_timer_slot_{slot:02d}"

    @property
    def _schedule(self) -> TimerSchedule | None:
        return next(
            (
                schedule
                for schedule in self.coordinator.data.schedules
                if schedule.slot == self._slot
            ),
            None,
        )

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
        return f"Timer slot {self._slot:02d}"

    @property
    def original_name(self) -> str:
        return self.name

    @property
    def is_on(self) -> bool:
        return self._schedule is not None or bool(
            self._program and self._program.enabled
        )

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        if self._schedule:
            return self._schedule.as_dict()
        return (
            self._program.as_dict()
            if self._program
            else {"slot": self._slot, "empty": True}
        )

    async def async_turn_on(self, **kwargs: Any) -> None:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="timer_slot_read_only",
        )

    async def async_turn_off(self, **kwargs: Any) -> None:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="timer_slot_read_only",
        )
