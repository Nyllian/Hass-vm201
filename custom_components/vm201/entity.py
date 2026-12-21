"""Shared entity behavior and registry synchronization."""

from __future__ import annotations

from homeassistant.core import callback
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import Vm201Coordinator
from .pyvm201 import Vm201Data


class Vm201Entity(CoordinatorEntity[Vm201Data]):
    """Base coordinator entity that synchronizes its original name."""

    _attr_has_entity_name = True
    coordinator: Vm201Coordinator

    def __init__(self, coordinator: Vm201Coordinator) -> None:
        super().__init__(coordinator)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.entry.entry_id)},
            manufacturer="Velleman",
            model="VM201",
            name="Velleman VM201",
            sw_version=coordinator.data.firmware_version,
        )

    @property
    def original_name(self) -> str | None:
        """Return the device-derived name used as the registry original name."""
        return None

    @callback
    def _handle_coordinator_update(self) -> None:
        self._async_sync_original_name()
        super()._handle_coordinator_update()

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        self._async_sync_original_name()

    @callback
    def _async_sync_original_name(self) -> None:
        if not self.entity_id:
            return
        registry = er.async_get(self.hass)
        entry = registry.async_get(self.entity_id)
        original_name = self.original_name
        if (
            entry is None
            or original_name is None
            or entry.original_name == original_name
        ):
            return
        registry.async_update_entity(self.entity_id, original_name=original_name)
