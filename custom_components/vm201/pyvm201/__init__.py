"""Async client for the Velleman VM201."""

from typing import Any

from .client import (
    Vm201AuthError,
    Vm201ConnectionError,
    Vm201ProtocolError,
    Vm201TcpClient,
)
from .models import (
    InputChannel,
    NtpSettings,
    OutputChannel,
    PulseUnit,
    ScheduleMask,
    TimerAction,
    TimerProgram,
    Vm201State,
)

__all__ = [
    "InputChannel",
    "NtpSettings",
    "OutputChannel",
    "PulseUnit",
    "ScheduleMask",
    "TimerAction",
    "TimerProgram",
    "Vm201AuthError",
    "Vm201ConnectionError",
    "Vm201HttpClient",
    "Vm201HttpEndpoints",
    "Vm201ProtocolError",
    "Vm201State",
    "Vm201TcpClient",
]


def __getattr__(name: str) -> Any:
    if name in {"Vm201HttpClient", "Vm201HttpEndpoints"}:
        from .http import Vm201HttpClient, Vm201HttpEndpoints

        return {
            "Vm201HttpClient": Vm201HttpClient,
            "Vm201HttpEndpoints": Vm201HttpEndpoints,
        }[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

