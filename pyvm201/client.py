"""Asynchronous HTTP client for verified VM201 web resources."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from aiohttp import BasicAuth, ClientError, ClientResponse, ClientSession, ClientTimeout
from yarl import URL

from .errors import Vm201AuthError, Vm201ConnectionError
from .models import TimerProgram, Vm201Data, Vm201Names
from .parsers import parse_names, parse_state


class Vm201Client:
    """Communicate with a VM201 through Home Assistant's shared session."""

    def __init__(
        self,
        session: ClientSession,
        host: str,
        username: str = "",
        password: str = "",
        *,
        http_port: int = 80,
        request_timeout: float = 10,
    ) -> None:
        raw_host = host.strip()
        if "://" in raw_host:
            base = URL(raw_host)
        else:
            base = URL.build(scheme="http", host=raw_host, port=http_port)
        self._base_url = base.with_path(f"{base.path.rstrip('/')}/")
        self._session = session
        self._auth = BasicAuth(username, password) if username or password else None
        self._timeout = ClientTimeout(total=request_timeout)

    async def _request(
        self,
        method: str,
        path: str,
        *,
        data: Mapping[str, Any] | None = None,
    ) -> str:
        try:
            async with self._session.request(
                method,
                self._base_url.join(
                    URL(path.lstrip("/") if self._base_url.path != "/" else path)
                ),
                auth=self._auth,
                data=data,
                timeout=self._timeout,
            ) as response:
                await self._raise_for_status(response)
                return await response.text(errors="replace")
        except Vm201AuthError:
            raise
        except (ClientError, TimeoutError) as err:
            raise Vm201ConnectionError(
                f"Could not communicate with VM201 at {self._base_url.host}"
            ) from err

    @staticmethod
    async def _raise_for_status(response: ClientResponse) -> None:
        if response.status in (401, 403):
            raise Vm201AuthError("VM201 rejected the configured credentials")
        if not 200 <= response.status < 300:
            path = response.request_info.url.path
            raise Vm201ConnectionError(
                f"VM201 returned HTTP {response.status} for {path}"
            )

    async def async_validate_connection(self) -> None:
        """Verify configured HTTP access."""
        await self._request("GET", "/")

    async def async_fetch_names(self) -> Vm201Names:
        """Fetch labels from the verified Manage names page."""
        return parse_names(await self._request("GET", "/names.html"))

    async def async_fetch_data(self, names: Vm201Names) -> Vm201Data:
        """Fetch live relay and input states from the verified status resource."""
        outputs, input_state = parse_state(
            await self._request("GET", "/cgi/status.cgi")
        )
        return Vm201Data(
            names=names,
            outputs=outputs,
            input_channel=input_state,
        )

    async def async_set_output(self, channel: int, enabled: bool) -> None:
        """Retain the previously supported output command contract."""
        self._validate_channel(channel)
        await self._request(
            "POST",
            "/cgi-bin/output.cgi",
            data={"channel": channel, "state": int(enabled)},
        )

    async def async_set_channel_timer(self, channel: int, enabled: bool) -> None:
        """Retain the previously supported per-channel timer command."""
        self._validate_channel(channel)
        await self._request(
            "POST",
            "/cgi-bin/output.cgi",
            data={"channel": channel, "timer": int(enabled)},
        )

    async def async_pulse_channel(self, channel: int, duration: int, unit: str) -> None:
        """Retain the previously supported pulse command contract."""
        self._validate_channel(channel)
        if duration not in range(1, 100) or unit not in {"s", "m", "h"}:
            raise ValueError("pulse duration must be 1..99 and unit must be s, m, or h")
        await self._request(
            "POST",
            "/cgi-bin/pulse.cgi",
            data={"channel": channel, "duration": duration, "unit": unit},
        )

    async def async_set_timer(self, timer: TimerProgram) -> None:
        """Retain the previously supported timer form contract."""
        if timer.slot not in range(1, 29):
            raise ValueError("timer slot must be between 1 and 28")
        if timer.channel_index not in range(8):
            raise ValueError("timer channel index must be between 0 and 7")
        data = timer.as_dict()
        data["weekday"] = "" if data["weekday"] is None else data["weekday"]
        await self._request("POST", "/cgi-bin/timer.cgi", data=data)

    async def async_clear_timer(self, slot: int) -> None:
        """Retain the previously supported timer clear command."""
        if slot not in range(1, 29):
            raise ValueError("timer slot must be between 1 and 28")
        await self._request(
            "POST",
            "/cgi-bin/timer.cgi",
            data={"slot": slot, "enabled": 0, "clear": 1},
        )

    @staticmethod
    def _validate_channel(channel: int) -> None:
        if channel not in range(1, 9):
            raise ValueError("channel must be between 1 and 8")
