"""Serialized HTTP/CGI adapter for VM201 configuration commands."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from types import TracebackType
from typing import Self

from aiohttp import BasicAuth, ClientResponse, ClientSession, ClientTimeout

from .models import NtpSettings, TimerProgram


class Vm201HttpError(Exception):
    """The VM201 HTTP configuration endpoint failed."""


@dataclass(frozen=True, slots=True)
class Vm201HttpEndpoints:
    """CGI paths and form field names, overridable for firmware variants."""

    relay: str = "/cgi-bin/output.cgi"
    channel_name: str = "/cgi-bin/name.cgi"
    input_name: str = "/cgi-bin/input.cgi"
    timer: str = "/cgi-bin/timer.cgi"
    ntp: str = "/cgi-bin/ntp.cgi"
    pulse: str = "/cgi-bin/pulse.cgi"
    sync_ntp: str = "/cgi-bin/ntp_sync.cgi"


class Vm201HttpClient:
    """Send one configuration request at a time to the VM201 web interface."""

    def __init__(
        self,
        host: str,
        port: int = 80,
        username: str = "",
        password: str = "",
        endpoints: Vm201HttpEndpoints | None = None,
        request_timeout: float = 10,
    ) -> None:
        self.base_url = f"http://{host}:{port}"
        self.auth = BasicAuth(username, password) if username or password else None
        self.endpoints = endpoints or Vm201HttpEndpoints()
        self.timeout = ClientTimeout(total=request_timeout)
        self._lock = asyncio.Lock()
        self._session: ClientSession | None = None

    async def __aenter__(self) -> Self:
        if self._session is None or self._session.closed:
            self._session = ClientSession(auth=self.auth, timeout=self.timeout)
        return self

    async def __aexit__(
        self,
        exc_type: type[BaseException] | None,
        exc: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        await self.close()

    async def close(self) -> None:
        if self._session is not None and not self._session.closed:
            await self._session.close()
        self._session = None

    async def _post(self, path: str, data: dict[str, object]) -> None:
        async with self._lock:
            if self._session is None or self._session.closed:
                self._session = ClientSession(auth=self.auth, timeout=self.timeout)
            async with self._session.post(
                f"{self.base_url}{path}", data=data
            ) as response:
                await self._ensure_success(response)

    @staticmethod
    async def _ensure_success(response: ClientResponse) -> None:
        if 200 <= response.status < 300:
            return
        body = (await response.text(errors="replace"))[:300]
        raise Vm201HttpError(
            f"VM201 HTTP endpoint returned {response.status}: {body or 'no body'}"
        )

    async def set_output(self, channel: int, enabled: bool) -> None:
        self._validate_channel(channel)
        await self._post(
            self.endpoints.relay,
            {"channel": channel, "state": int(enabled)},
        )

    async def set_channel_timer(self, channel: int, enabled: bool) -> None:
        self._validate_channel(channel)
        await self._post(
            self.endpoints.relay,
            {"channel": channel, "timer": int(enabled)},
        )

    async def pulse_channel(self, channel: int, duration: int, unit: str) -> None:
        self._validate_channel(channel)
        if duration not in range(1, 100) or unit not in {"s", "m", "h"}:
            raise ValueError("pulse duration must be 1..99 and unit must be s, m, or h")
        await self._post(
            self.endpoints.pulse,
            {"channel": channel, "duration": duration, "unit": unit},
        )

    async def rename_channel(self, mask: int, name: str) -> None:
        if not 1 <= mask <= 0xFF:
            raise ValueError("channel mask must be between 1 and 255")
        cleaned = "".join(char for char in name if 0x20 <= ord(char) <= 0x7E)[:16]
        await self._post(
            self.endpoints.channel_name, {"channel_mask": mask, "name": cleaned}
        )

    async def rename_input(self, name: str) -> None:
        await self._post(self.endpoints.input_name, {"name": name})

    async def set_timer(self, timer: TimerProgram) -> None:
        self._validate_channel(timer.channel_index + 1)
        if timer.slot not in range(1, 29):
            raise ValueError("timer slot must be between 1 and 28")
        await self._post(
            self.endpoints.timer,
            {key: "" if value is None else value for key, value in timer.as_dict().items()},
        )

    async def clear_timer(self, slot: int) -> None:
        if slot not in range(1, 29):
            raise ValueError("timer slot must be between 1 and 28")
        await self._post(self.endpoints.timer, {"slot": slot, "enabled": 0, "clear": 1})

    async def configure_ntp(self, settings: NtpSettings) -> None:
        if not -720 <= settings.timezone_offset_minutes <= 840:
            raise ValueError("timezone offset must be between -720 and 840 minutes")
        await self._post(self.endpoints.ntp, settings.as_dict())

    async def sync_ntp(self) -> None:
        await self._post(self.endpoints.sync_ntp, {"sync": 1})

    @staticmethod
    def _validate_channel(channel: int) -> None:
        if channel not in range(1, 9):
            raise ValueError("channel must be between 1 and 8")
