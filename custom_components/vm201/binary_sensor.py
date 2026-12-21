"""VM201 digital input binary sensor."""

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import Vm201Coordinator
from .entity import Vm201Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([Vm201InputSensor(entry.runtime_data.coordinator)])


class Vm201InputSensor(Vm201Entity, BinarySensorEntity):
    """Represent the physical VM201 input."""

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_input_1"

    @property
    def name(self) -> str:
        return self.coordinator.data.names.input_name

    @property
    def original_name(self) -> str:
        return self.name

    @property
    def is_on(self) -> bool:
        return self.coordinator.data.input_channel.is_active

    _attr_translation_key = "digital_input"
