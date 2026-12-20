"""Domain models for the VM201."""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import StrEnum
from typing import Literal


class ScheduleMask(StrEnum):
    DAY = "day"
    WEEKEND = "weekend"
    WORKING_DAYS = "working_days"
    EVERY_DAY = "every_day"
    EXCEPT_SUNDAY = "except_sunday"


class PulseUnit(StrEnum):
    SECONDS = "s"
    MINUTES = "m"
    HOURS = "h"


class TimerAction(StrEnum):
    ON = "on"
    OFF = "off"
    PULSE = "pulse"


@dataclass(slots=True)
class OutputChannel:
    index: int
    name: str
    display_name: str = ""
    is_on: bool = False
    timer_running: bool = False


@dataclass(slots=True)
class InputChannel:
    name: str = "Input 1"
    is_active: bool = False


@dataclass(slots=True)
class TimerProgram:
    slot: int
    channel_index: int
    name: str = ""
    enabled: bool = True
    schedule: ScheduleMask = ScheduleMask.EVERY_DAY
    weekday: int | None = None
    hour: int = 0
    minute: int = 0
    action: TimerAction = TimerAction.ON
    pulse_duration: int = 1
    pulse_unit: PulseUnit = PulseUnit.SECONDS

    def as_dict(self) -> dict[str, object]:
        return {
            "slot": self.slot,
            "channel_index": self.channel_index,
            "name": self.name,
            "enabled": self.enabled,
            "schedule": self.schedule.value,
            "weekday": self.weekday,
            "hour": self.hour,
            "minute": self.minute,
            "action": self.action.value,
            "pulse_duration": self.pulse_duration,
            "pulse_unit": self.pulse_unit.value,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> TimerProgram:
        return cls(
            slot=int(data["slot"]),
            channel_index=int(data["channel_index"]),
            name=str(data.get("name", "")),
            enabled=bool(data.get("enabled", True)),
            schedule=ScheduleMask(str(data.get("schedule", "every_day"))),
            weekday=None if data.get("weekday") is None else int(data["weekday"]),
            hour=int(data.get("hour", 0)),
            minute=int(data.get("minute", 0)),
            action=TimerAction(str(data.get("action", "on"))),
            pulse_duration=int(data.get("pulse_duration", 1)),
            pulse_unit=PulseUnit(str(data.get("pulse_unit", "s"))),
        )


@dataclass(slots=True)
class NtpSettings:
    enabled: bool = True
    server: str = "pool.ntp.org"
    timezone_offset_minutes: int = 60
    dst_enabled: bool = True
    last_synced_iso: str | None = None

    def as_dict(self) -> dict[str, object]:
        return {
            "enabled": self.enabled,
            "server": self.server,
            "timezone_offset_minutes": self.timezone_offset_minutes,
            "dst_enabled": self.dst_enabled,
            "last_synced_iso": self.last_synced_iso,
        }

    @classmethod
    def from_dict(cls, data: dict[str, object]) -> NtpSettings:
        return cls(
            enabled=bool(data.get("enabled", True)),
            server=str(data.get("server", "pool.ntp.org")),
            timezone_offset_minutes=int(data.get("timezone_offset_minutes", 60)),
            dst_enabled=bool(data.get("dst_enabled", True)),
            last_synced_iso=(
                str(data["last_synced_iso"]) if data.get("last_synced_iso") else None
            ),
        )


@dataclass(slots=True)
class Vm201State:
    outputs: list[OutputChannel] = field(
        default_factory=lambda: [OutputChannel(i, f"Relay {i + 1}") for i in range(8)]
    )
    input_channel: InputChannel = field(default_factory=InputChannel)
    timers: dict[int, TimerProgram] = field(default_factory=dict)
    ntp: NtpSettings = field(default_factory=NtpSettings)
    connected: bool = False
    auth_mode: Literal["none", "required", "failed"] = "none"

