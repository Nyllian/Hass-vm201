"""Immutable VM201 data models."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from enum import StrEnum
from typing import Any


@dataclass(frozen=True, slots=True)
class Vm201Names:
    outputs: tuple[str, ...] = tuple(f"Relay {index}" for index in range(1, 9))
    input_name: str = "Input"

    def __post_init__(self) -> None:
        if len(self.outputs) != 8:
            raise ValueError("VM201 requires exactly eight output names")

    def changed_from(self, other: Vm201Names) -> bool:
        return self != other

    def as_dict(self) -> dict[str, Any]:
        return {
            "outputs": list(self.outputs),
            "input_name": self.input_name,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Vm201Names:
        outputs = value.get("outputs")
        if not isinstance(outputs, list) or len(outputs) != 8:
            raise ValueError("Cached VM201 names must contain exactly eight outputs")
        return cls(
            tuple(str(name) for name in outputs),
            str(value.get("input_name", "Input")),
        )


@dataclass(frozen=True, slots=True)
class OutputState:
    index: int
    is_on: bool
    timer_running: bool


@dataclass(frozen=True, slots=True)
class InputState:
    is_active: bool


@dataclass(frozen=True, slots=True)
class TimerSchedule:
    slot: int
    channel_index: int
    day: str
    time: str
    action: str

    def as_dict(self) -> dict[str, Any]:
        return {
            "slot": self.slot,
            "channel": self.channel_index + 1,
            "day": self.day,
            "time": self.time,
            "action": self.action,
        }


class TimerAction(StrEnum):
    ON = "on"
    OFF = "off"
    PULSE = "pulse"


@dataclass(frozen=True, slots=True)
class TimerProgram:
    """Backward-compatible persisted timer-slot command."""

    slot: int
    channel_index: int
    name: str = ""
    enabled: bool = True
    schedule: str = "every_day"
    weekday: int | None = None
    hour: int = 0
    minute: int = 0
    action: TimerAction = TimerAction.ON
    pulse_duration: int = 1
    pulse_unit: str = "s"

    def as_dict(self) -> dict[str, Any]:
        return {
            "slot": self.slot,
            "channel_index": self.channel_index,
            "name": self.name,
            "enabled": self.enabled,
            "schedule": self.schedule,
            "weekday": self.weekday,
            "hour": self.hour,
            "minute": self.minute,
            "action": self.action.value,
            "pulse_duration": self.pulse_duration,
            "pulse_unit": self.pulse_unit,
        }

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> TimerProgram:
        return cls(
            slot=int(value["slot"]),
            channel_index=int(value["channel_index"]),
            name=str(value.get("name", "")),
            enabled=bool(value.get("enabled", True)),
            schedule=str(value.get("schedule", "every_day")),
            weekday=(
                int(value["weekday"]) if value.get("weekday") is not None else None
            ),
            hour=int(value.get("hour", 0)),
            minute=int(value.get("minute", 0)),
            action=TimerAction(str(value.get("action", "on"))),
            pulse_duration=int(value.get("pulse_duration", 1)),
            pulse_unit=str(value.get("pulse_unit", "s")),
        )


@dataclass(frozen=True, slots=True)
class Vm201Data:
    names: Vm201Names = field(default_factory=Vm201Names)
    outputs: tuple[OutputState, ...] = tuple(
        OutputState(index, False, False) for index in range(8)
    )
    input_channel: InputState = field(default_factory=lambda: InputState(False))
    schedules: tuple[TimerSchedule, ...] = ()
    timer_programs: tuple[TimerProgram, ...] = ()
    device_name: str = "Velleman VM201"
    firmware_version: str | None = None

    def with_names(self, names: Vm201Names) -> Vm201Data:
        return replace(self, names=names)

    def schedules_for_channel(self, channel_index: int) -> tuple[TimerSchedule, ...]:
        """Return parsed schedules, falling back to legacy stored programs."""
        parsed = tuple(
            schedule
            for schedule in self.schedules
            if schedule.channel_index == channel_index
        )
        if parsed:
            return parsed
        return tuple(
            TimerSchedule(
                slot=program.slot,
                channel_index=program.channel_index,
                day=program.schedule,
                time=f"{program.hour:02d}:{program.minute:02d}",
                action=program.action.value,
            )
            for program in self.timer_programs
            if program.channel_index == channel_index
        )
