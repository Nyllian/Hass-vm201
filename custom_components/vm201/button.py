"""Immediate VM201 name refresh button."""

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import UpdateFailed

from .const import DOMAIN
from .coordinator import Vm201Coordinator
from .entity import Vm201Entity


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    async_add_entities([Vm201RefreshNamesButton(entry.runtime_data.coordinator)])


class Vm201RefreshNamesButton(Vm201Entity, ButtonEntity):
    """Refresh all VM201 labels immediately."""

    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.entry.entry_id}_refresh_names"
        self._attr_translation_key = "refresh_names"

    async def async_press(self) -> None:
        try:
            await self.coordinator.async_refresh_names(report_error=True)
        except UpdateFailed as err:
            raise HomeAssistantError(
                translation_domain=DOMAIN,
                translation_key="name_refresh_failed",
                translation_placeholders={"error": str(err)},
            ) from err
