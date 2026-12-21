"""Asynchronous HTTP client for verified VM201 web resources."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from aiohttp import BasicAuth, ClientError, ClientResponse, ClientSession, ClientTimeout
from yarl import URL

from .errors import Vm201AuthError, Vm201ConnectionError
from .models import TimerProgram, TimerSchedule, Vm201Data, Vm201Names
from .parsers import (
    parse_form_action,
    parse_names,
    parse_schedules,
    parse_state,
    parse_toggle_actions,
)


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
        self._latest_names = Vm201Names()

    async def _request(
        self,
        method: str,
        path: str,
        *,
        data: Mapping[str, Any] | None = None,
    ) -> str:
        relative = URL(path)
        if relative.scheme or relative.host:
            raise Vm201ConnectionError("VM201 returned an unsafe external action URL")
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
        self._latest_names = parse_names(await self._request("GET", "/names.html"))
        return self._latest_names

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

    async def async_fetch_schedules(
        self, names: Vm201Names
    ) -> tuple[TimerSchedule, ...]:
        """Fetch raw schedule rows from the verified timer overview page."""
        return parse_schedules(
            await self._request("GET", "/timers.html"),
            names,
        )

    async def async_set_output(self, channel: int, enabled: bool) -> Vm201Data:
        """Idempotently toggle one relay using the live status-page action."""
        self._validate_channel(channel)
        current = await self.async_fetch_data(self._latest_names)
        index = channel - 1
        if current.outputs[index].is_on == enabled:
            return current
        actions = parse_toggle_actions(await self._request("GET", "/index.html"))
        await self._request("GET", actions["led"][index])
        verified = await self.async_fetch_data(self._latest_names)
        if verified.outputs[index].is_on != enabled:
            raise Vm201ConnectionError(
                f"VM201 did not apply the requested state for relay {channel}"
            )
        return verified

    async def async_set_channel_timer(self, channel: int, enabled: bool) -> Vm201Data:
        """Idempotently toggle one timer using the live status-page action."""
        self._validate_channel(channel)
        current = await self.async_fetch_data(self._latest_names)
        index = channel - 1
        if current.outputs[index].timer_running == enabled:
            return current
        actions = parse_toggle_actions(await self._request("GET", "/index.html"))
        await self._request("GET", actions["timer"][index])
        verified = await self.async_fetch_data(self._latest_names)
        if verified.outputs[index].timer_running != enabled:
            raise Vm201ConnectionError(
                f"VM201 did not apply the requested timer state for relay {channel}"
            )
        return verified

    async def async_set_timer(self, timer: TimerProgram) -> None:
        """Submit one timer through the actual form discovered from the device."""
        if timer.slot not in range(1, 29):
            raise ValueError("timer slot must be between 1 and 28")
        if timer.channel_index not in range(8):
            raise ValueError("timer channel index must be between 0 and 7")
        if timer.pulse_unit != "s":
            raise ValueError("VM201 firmware supports pulse durations in seconds only")
        edit_page = await self._request("GET", f"/edit.html?row={timer.slot - 1}")
        action = parse_form_action(edit_page, form_contains="prgaction")
        day_map = {
            "day": ((timer.weekday + 1) % 7) if timer.weekday is not None else 1,
            "weekend": 7,
            "working_days": 8,
            "except_sunday": 9,
            "every_day": 10,
        }
        await self._request(
            "POST",
            action,
            data={
                "row": timer.slot,
                "channel": (timer.channel_index + 1) if timer.enabled else 0,
                "prgday": day_map[timer.schedule],
                "prghour": timer.hour,
                "prgmin": timer.minute,
                "prgaction": {
                    "off": 1,
                    "on": 2,
                    "pulse": 3,
                }[timer.action.value],
                "prgpulse": timer.pulse_duration,
            },
        )

    async def async_clear_timer(self, slot: int) -> None:
        """Clear one timer through the actual form discovered from the device."""
        if slot not in range(1, 29):
            raise ValueError("timer slot must be between 1 and 28")
        edit_page = await self._request("GET", f"/edit.html?row={slot - 1}")
        action = parse_form_action(edit_page, form_contains="prgaction")
        await self._request(
            "POST",
            action,
            data={
                "row": slot,
                "channel": 0,
                "prgday": 10,
                "prghour": 0,
                "prgmin": 0,
                "prgaction": 0,
                "prgpulse": 0,
            },
        )

    @staticmethod
    def _validate_channel(channel: int) -> None:
        if channel not in range(1, 9):
            raise ValueError("channel must be between 1 and 8")
