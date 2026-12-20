"""Binary sensors for VM201 state."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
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
        [Vm201InputSensor(coordinator), Vm201ConnectionSensor(coordinator)]
    )


class Vm201InputSensor(Vm201Entity, BinarySensorEntity):
    """Represent the physical VM201 input."""

    _attr_device_class = BinarySensorDeviceClass.POWER

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_input_1"
        self._attr_name = "Input 1"

    @property
    def is_on(self) -> bool:
        return self.coordinator.state.input_channel.is_active


class Vm201ConnectionSensor(Vm201Entity, BinarySensorEntity):
    """Represent TCP connectivity."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_tcp_link"
        self._attr_name = "TCP link"

    @property
    def is_on(self) -> bool:
        return self.coordinator.state.connected

