"""Asynchronous VM201 HTTP client and deterministic parsers."""

from typing import Any

from .errors import (
    Vm201AuthError,
    Vm201ConnectionError,
    Vm201Error,
    Vm201ParseError,
)
from .models import (
    InputState,
    OutputState,
    TimerAction,
    TimerProgram,
    TimerSchedule,
    Vm201Data,
    Vm201Names,
)

__all__ = [
    "InputState",
    "OutputState",
    "TimerAction",
    "TimerProgram",
    "TimerSchedule",
    "Vm201AuthError",
    "Vm201Client",
    "Vm201ConnectionError",
    "Vm201Data",
    "Vm201Error",
    "Vm201Names",
    "Vm201ParseError",
]


def __getattr__(name: str) -> Any:
    if name == "Vm201Client":
        from .client import Vm201Client

        return Vm201Client
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
