"""Selection entities."""

from __future__ import annotations

from homeassistant.components.select import SelectEntity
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
    async_add_entities([Vm201ActiveTimer(entry.runtime_data)])


class Vm201ActiveTimer(Vm201Entity, SelectEntity):
    """Select a timer slot for UI-oriented automation."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = [str(slot) for slot in range(1, 29)]

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._selected = "1"
        self._attr_unique_id = f"{coordinator.entry.entry_id}_active_timer_slot"
        self._attr_name = "Active timer slot"

    @property
    def current_option(self) -> str:
        return self._selected

    async def async_select_option(self, option: str) -> None:
        if option not in self.options:
            raise ValueError(f"invalid timer slot: {option}")
        self._selected = option
        self.async_write_ha_state()

