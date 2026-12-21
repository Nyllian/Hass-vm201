"""Vendored VM201 protocol package for the Home Assistant integration."""

from .client import Vm201Client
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
