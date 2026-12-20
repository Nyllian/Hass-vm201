"""Buttons for explicit VM201 synchronization."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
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
    async_add_entities(
        [Vm201StatusButton(coordinator), Vm201NtpButton(coordinator)]
    )


class Vm201Button(Vm201Entity, ButtonEntity):
    """Base synchronization button."""

    _attr_entity_category = EntityCategory.CONFIG


class Vm201StatusButton(Vm201Button):
    """Request an immediate TCP status push."""

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_sync_status"
        self._attr_name = "Sync status"

    async def async_press(self) -> None:
        await self.coordinator.async_sync_status()


class Vm201NtpButton(Vm201Button):
    """Force an SNTP synchronization."""

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_sync_ntp"
        self._attr_name = "Sync NTP"

    async def async_press(self) -> None:
        await self.coordinator.async_sync_ntp()

