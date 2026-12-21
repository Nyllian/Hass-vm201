import json
from pathlib import Path
from types import SimpleNamespace

import pytest

pytest.importorskip("homeassistant")

from homeassistant.components.switch import SwitchDeviceClass
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.entity import EntityCategory

from custom_components.vm201 import async_migrate_entry
from custom_components.vm201.binary_sensor import Vm201InputSensor
from custom_components.vm201.button import Vm201RefreshNamesButton
from custom_components.vm201.entity import Vm201Entity
from custom_components.vm201.pyvm201 import Vm201Data
from custom_components.vm201.switch import (
    Vm201ChannelTimerSwitch,
    Vm201RelaySwitch,
    Vm201TimerSlotSwitch,
)


def coordinator() -> SimpleNamespace:
    return SimpleNamespace(
        entry=SimpleNamespace(entry_id="entry"),
        data=Vm201Data(),
        async_add_listener=lambda listener: lambda: None,
    )


def test_entity_categories_translation_keys_and_device_classes() -> None:
    fake = coordinator()
    relay = Vm201RelaySwitch(fake, 0)
    timer = Vm201ChannelTimerSwitch(fake, 0)
    input_sensor = Vm201InputSensor(fake)
    refresh = Vm201RefreshNamesButton(fake)
    raw_schedule = Vm201TimerSlotSwitch(fake, 1)

    assert relay.entity_category is None
    assert relay.translation_key == "relay"
    assert relay.device_class is SwitchDeviceClass.SWITCH
    assert timer.entity_category is EntityCategory.CONFIG
    assert timer.translation_key == "relay_timer"
    assert timer.device_class is None
    assert timer.unique_id == "entry_relay_1_timer"
    assert input_sensor.entity_category is None
    assert input_sensor.translation_key == "digital_input"
    assert refresh.translation_key == "refresh_names"
    assert raw_schedule.entity_category is EntityCategory.DIAGNOSTIC
    assert raw_schedule.entity_registry_enabled_default is False


def test_icon_translation_file_contains_all_entity_keys() -> None:
    icons = json.loads(
        (Path("custom_components") / "vm201" / "icons.json").read_text(encoding="utf-8")
    )

    assert icons["entity"]["switch"]["relay"]["state"]["on"] == (
        "mdi:electric-switch-closed"
    )
    assert icons["entity"]["switch"]["relay_timer"]["state"]["on"] == (
        "mdi:timer-outline"
    )
    assert icons["entity"]["binary_sensor"]["digital_input"]["default"] == "mdi:import"
    assert icons["entity"]["button"]["refresh_names"]["default"] == "mdi:refresh"


def test_original_name_sync_preserves_user_name(monkeypatch) -> None:
    registry_entry = SimpleNamespace(
        original_name="Old device name",
        name="My custom dashboard name",
    )

    class Registry:
        def __init__(self) -> None:
            self.updates = []

        def async_get(self, entity_id):
            assert entity_id == "switch.vm201_relay_1"
            return registry_entry

        def async_update_entity(self, entity_id, **kwargs):
            self.updates.append((entity_id, kwargs))
            return SimpleNamespace(
                original_name=kwargs["original_name"],
                name=registry_entry.name,
            )

    registry = Registry()
    monkeypatch.setattr(er, "async_get", lambda hass: registry)
    entity = SimpleNamespace(
        entity_id="switch.vm201_relay_1",
        original_name="New device name",
        hass=object(),
    )

    Vm201Entity._async_sync_original_name(entity)

    assert registry.updates == [
        ("switch.vm201_relay_1", {"original_name": "New device name"})
    ]
    assert registry_entry.name == "My custom dashboard name"


@pytest.mark.asyncio
async def test_migration_preserves_controls_and_removes_only_stale_entities(
    monkeypatch,
) -> None:
    entries = [
        SimpleNamespace(
            domain="switch",
            entity_id="switch.vm201_relay_1_timer",
            unique_id="entry_channel_timer_1",
        ),
        SimpleNamespace(
            domain="switch",
            entity_id="switch.vm201_relay_1",
            unique_id="entry_relay_1",
        ),
        SimpleNamespace(
            domain="text",
            entity_id="text.vm201_relay_1_name",
            unique_id="entry_relay_1_name",
        ),
        SimpleNamespace(
            domain="switch",
            entity_id="switch.vm201_timer_slot_01",
            unique_id="entry_timer_slot_01",
        ),
    ]

    class Registry:
        def __init__(self) -> None:
            self.updated = []
            self.removed = []

        def async_update_entity(self, entity_id, **kwargs):
            self.updated.append((entity_id, kwargs))

        def async_remove(self, entity_id):
            self.removed.append(entity_id)

    registry = Registry()
    monkeypatch.setattr(er, "async_get", lambda hass: registry)
    monkeypatch.setattr(
        er,
        "async_entries_for_config_entry",
        lambda registry_arg, entry_id: entries,
    )
    entry_updates = []
    hass = SimpleNamespace(
        config_entries=SimpleNamespace(
            async_update_entry=lambda entry, **kwargs: entry_updates.append(kwargs)
        )
    )
    entry = SimpleNamespace(
        entry_id="entry",
        version=2,
        data={"host": "192.0.2.10", "tcp_port": 9760},
    )

    assert await async_migrate_entry(hass, entry)
    assert registry.updated == [
        (
            "switch.vm201_relay_1_timer",
            {"new_unique_id": "entry_relay_1_timer"},
        )
    ]
    assert registry.removed == ["text.vm201_relay_1_name"]
    assert entry_updates[0]["version"] == 3
    assert entry_updates[0]["data"] == {"host": "192.0.2.10"}
