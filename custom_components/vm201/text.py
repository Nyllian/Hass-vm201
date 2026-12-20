"""Text configuration entities."""

from __future__ import annotations

from homeassistant.components.text import TextEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity import EntityCategory
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import Vm201Coordinator
from .entity import Vm201Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry[Vm201Coordinator],
    async_add_entities: AddEntitiesCallback,
) -> None:
    coordinator = entry.runtime_data
    entities: list[Vm201Entity] = [
        *(Vm201RelayName(coordinator, index) for index in range(8)),
        Vm201InputName(coordinator),
        *(Vm201TimerName(coordinator, slot) for slot in range(1, 29)),
        Vm201NtpServer(coordinator),
    ]
    async_add_entities(entities)


class Vm201ConfigText(Vm201Entity, TextEntity):
    """Base for VM201 configuration text."""

    _attr_entity_category = EntityCategory.CONFIG


class Vm201RelayName(Vm201ConfigText):
    """VM201 relay hardware name."""

    def __init__(self, coordinator: Vm201Coordinator, index: int) -> None:
        super().__init__(coordinator)
        self.index = index
        self._attr_unique_id = f"{coordinator.entry.entry_id}_relay_{index + 1}_name"
        self._attr_name = f"Relay {index + 1} name"
        self._attr_native_max = 16
        self._attr_pattern = r"^[\x20-\x7E]{0,16}$"

    @property
    def native_value(self) -> str:
        return self.coordinator.state.outputs[self.index].name

    async def async_set_value(self, value: str) -> None:
        await self.coordinator.async_rename_output(self.index, value)


class Vm201InputName(Vm201ConfigText):
    """Digital input name."""

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_input_1_name"
        self._attr_name = "Input 1 name"
        self._attr_native_max = 64

    @property
    def native_value(self) -> str:
        return self.coordinator.state.input_channel.name

    async def async_set_value(self, value: str) -> None:
        await self.coordinator.http.rename_input(value)
        self.coordinator.state.input_channel.name = value
        await self.coordinator.async_save()


class Vm201TimerName(Vm201ConfigText):
    """Home Assistant name for a timer slot."""

    def __init__(self, coordinator: Vm201Coordinator, slot: int) -> None:
        super().__init__(coordinator)
        self.slot = slot
        self._attr_unique_id = f"{coordinator.entry.entry_id}_timer_slot_{slot:02d}_name"
        self._attr_name = f"Timer slot {slot:02d} name"
        self._attr_native_max = 128

    @property
    def native_value(self) -> str:
        timer = self.coordinator.state.timers.get(self.slot)
        return timer.name if timer else ""

    async def async_set_value(self, value: str) -> None:
        timer = self.coordinator.state.timers.get(self.slot)
        if timer is None:
            raise ValueError(f"Create timer slot {self.slot} before assigning a name")
        timer.name = value
        await self.coordinator.async_set_timer(timer)


class Vm201NtpServer(Vm201ConfigText):
    """NTP server name."""

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_ntp_server"
        self._attr_name = "NTP server"

    @property
    def native_value(self) -> str:
        return self.coordinator.state.ntp.server

    async def async_set_value(self, value: str) -> None:
        self.coordinator.state.ntp.server = value
        await self.coordinator.http.configure_ntp(self.coordinator.state.ntp)
        await self.coordinator.async_save()

