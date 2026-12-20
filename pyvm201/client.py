"""Persistent asynchronous TCP client for the VM201."""

from __future__ import annotations

import asyncio
import inspect
from collections.abc import Awaitable, Callable

from .models import Vm201State
from .protocol import (
    CMD_AUTH_OK,
    CMD_AUTH_REQUIRED,
    CMD_CHANNEL_NAME,
    CMD_DISCONNECT,
    CMD_PASSWORD,
    CMD_STATUS_PUSH,
    CMD_STATUS_REQUEST,
    CMD_USERNAME,
    ChecksumMode,
    build_frame,
    detect_checksum,
    extract_frames,
    sanitize_ascii,
)

from .protocol import Vm201ProtocolError

StateCallback = Callable[[Vm201State, dict[str, object]], Awaitable[None] | None]


class Vm201ConnectionError(Exception):
    """The VM201 could not be reached or maintained a connection."""


class Vm201AuthError(Exception):
    """The VM201 rejected the configured credentials."""


class Vm201TcpClient:
    """Receive local pushes and send commands over the VM201 TCP protocol."""

    def __init__(
        self,
        host: str,
        port: int = 9760,
        username: str = "",
        password: str = "",
        on_state: StateCallback | None = None,
        on_connection: Callable[[bool], Awaitable[None] | None] | None = None,
        reconnect_delays: tuple[float, ...] = (1, 2, 5, 15, 60),
        request_timeout: float = 30,
    ) -> None:
        self.host = host
        self.port = port
        self.username = username
        self.password = password
        self.on_state = on_state
        self.on_connection = on_connection
        self.reconnect_delays = reconnect_delays
        self.request_timeout = request_timeout
        self.state = Vm201State()
        self._checksum_mode: ChecksumMode = "twos"
        self._checksum_locked = False
        self._reader: asyncio.StreamReader | None = None
        self._writer: asyncio.StreamWriter | None = None
        self._stop = asyncio.Event()
        self._tx_lock = asyncio.Lock()

    async def _notify_state(self, event: dict[str, object]) -> None:
        if self.on_state is None:
            return
        result = self.on_state(self.state, event)
        if inspect.isawaitable(result):
            await result

    async def _notify_connection(self, connected: bool) -> None:
        changed = self.state.connected != connected
        self.state.connected = connected
        if changed and self.on_connection is not None:
            result = self.on_connection(connected)
            if inspect.isawaitable(result):
                await result

    async def send(self, command: int, payload: bytes = b"") -> None:
        writer = self._writer
        if writer is None or writer.is_closing():
            raise Vm201ConnectionError("VM201 TCP connection is not available")
        async with self._tx_lock:
            writer.write(build_frame(command, payload, self._checksum_mode))
            await writer.drain()

    async def request_status(self) -> None:
        await self.send(CMD_STATUS_REQUEST)

    async def close(self) -> None:
        self._stop.set()
        if self._writer is not None:
            self._writer.close()
            await self._writer.wait_closed()
            self._writer = None
        await self._notify_connection(False)

    async def set_output(self, channel_index: int, is_on: bool) -> None:
        raise NotImplementedError(
            "VM201 firmware output-control payloads must be supplied by the HTTP "
            "adapter; no documented safe binary command is available."
        )

    def _detect_checksum(self, frame: bytes) -> None:
        if self._checksum_locked or len(frame) < 5:
            return
        mode = detect_checksum(frame)
        if mode is not None:
            self._checksum_mode = mode
            self._checksum_locked = True

    async def handle_frame(self, frame: bytes, auth_sent: bool) -> bool:
        self._detect_checksum(frame)
        if len(frame) < 5:
            raise Vm201ProtocolError("VM201 frame is shorter than five bytes")
        command = frame[2]
        payload = frame[3:-2]

        if command == CMD_AUTH_REQUIRED:
            if auth_sent:
                self.state.auth_mode = "failed"
                raise Vm201AuthError("VM201 rejected the username or password")
            self.state.auth_mode = "required"
            return False

        if command == CMD_DISCONNECT:
            if auth_sent:
                self.state.auth_mode = "failed"
                raise Vm201AuthError("VM201 closed the session after authentication")
            raise Vm201ConnectionError("VM201 requested a disconnect")

        if command == CMD_AUTH_OK:
            self.state.auth_mode = "required" if auth_sent else "none"
            await self._notify_connection(True)
            return True

        if command == CMD_CHANNEL_NAME:
            if len(payload) < 17:
                raise Vm201ProtocolError("VM201 channel-name frame is truncated")
            mask = payload[0]
            name = (
                payload[1:17]
                .split(b"\x00", 1)[0]
                .decode("ascii", errors="replace")
                .strip()
            )
            for index in range(8):
                if mask & (1 << index):
                    self.state.outputs[index].name = name or f"Relay {index + 1}"
            await self._notify_state(
                {"event": "vm201_channel_name_changed", "mask": mask, "name": name}
            )

        elif command == CMD_STATUS_PUSH:
            if len(payload) < 3:
                raise Vm201ProtocolError("VM201 status frame is truncated")
            relay_mask, timer_mask, input_byte = payload[:3]
            changed_relays: list[int] = []
            changed_timers: list[int] = []
            for index, output in enumerate(self.state.outputs):
                is_on = bool(relay_mask & (1 << index))
                timer_running = bool(timer_mask & (1 << index))
                if output.is_on != is_on:
                    changed_relays.append(index + 1)
                    output.is_on = is_on
                if output.timer_running != timer_running:
                    changed_timers.append(index + 1)
                    output.timer_running = timer_running
            input_active = input_byte == 0x01
            input_changed = self.state.input_channel.is_active != input_active
            self.state.input_channel.is_active = input_active
            await self._notify_state(
                {
                    "event": "vm201_state_changed",
                    "changed_relays": changed_relays,
                    "changed_timers": changed_timers,
                    "input_active": input_active,
                    "input_changed": input_changed,
                }
            )
        return True

    async def run_forever(self) -> None:
        attempt = 0
        while not self._stop.is_set():
            try:
                self._reader, self._writer = await asyncio.open_connection(
                    self.host, self.port
                )
                buffer = bytearray()
                auth_sent = False
                attempt = 0
                while not self._stop.is_set():
                    try:
                        chunk = await asyncio.wait_for(
                            self._reader.read(4096), self.request_timeout
                        )
                    except TimeoutError:
                        if self.state.connected:
                            await self.request_status()
                        continue
                    if not chunk:
                        raise Vm201ConnectionError("VM201 closed the TCP connection")
                    buffer.extend(chunk)
                    for frame in extract_frames(buffer):
                        ready = await self.handle_frame(frame, auth_sent)
                        if not ready and not auth_sent:
                            auth_sent = True
                            await self.send(
                                CMD_USERNAME, sanitize_ascii(self.username, 9)
                            )
                            await self.send(
                                CMD_PASSWORD, sanitize_ascii(self.password, 9)
                            )
                        elif ready and frame[2] == CMD_AUTH_OK:
                            await self.request_status()
            except Vm201AuthError:
                await self._notify_connection(False)
                raise
            except (OSError, Vm201ConnectionError, Vm201ProtocolError):
                await self._notify_connection(False)
                delay = self.reconnect_delays[
                    min(attempt, len(self.reconnect_delays) - 1)
                ]
                attempt += 1
                try:
                    await asyncio.wait_for(self._stop.wait(), delay)
                except TimeoutError:
                    pass
            finally:
                if self._writer is not None:
                    self._writer.close()
                    await self._writer.wait_closed()
                    self._writer = None

