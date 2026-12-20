"""Number configuration entities."""

from __future__ import annotations

from homeassistant.components.number import NumberEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTime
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
    async_add_entities([Vm201TimezoneOffset(entry.runtime_data)])


class Vm201TimezoneOffset(Vm201Entity, NumberEntity):
    """Timezone offset used by the VM201 NTP client."""

    _attr_entity_category = EntityCategory.CONFIG
    _attr_native_min_value = -720
    _attr_native_max_value = 840
    _attr_native_step = 15
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_ntp_tz_offset"
        self._attr_name = "NTP timezone offset"

    @property
    def native_value(self) -> int:
        return self.coordinator.state.ntp.timezone_offset_minutes

    async def async_set_native_value(self, value: float) -> None:
        self.coordinator.state.ntp.timezone_offset_minutes = int(value)
        await self.coordinator.http.configure_ntp(self.coordinator.state.ntp)
        await self.coordinator.async_save()

