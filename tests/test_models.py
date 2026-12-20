import pytest

from pyvm201 import PulseUnit, ScheduleMask, TimerAction, TimerProgram


def test_timer_round_trip() -> None:
    timer = TimerProgram(
        slot=28,
        channel_index=7,
        name="Weekend",
        enabled=False,
        schedule=ScheduleMask.WEEKEND,
        hour=23,
        minute=59,
        action=TimerAction.PULSE,
        pulse_duration=99,
        pulse_unit=PulseUnit.SECONDS,
    )

    assert TimerProgram.from_dict(timer.as_dict()) == timer


def test_model_rejects_unknown_enum_values() -> None:
    with pytest.raises(ValueError):
        TimerProgram.from_dict({"slot": 1, "channel_index": 0, "schedule": "invalid"})

