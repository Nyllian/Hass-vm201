import pytest

from pyvm201.client import Vm201AuthError, Vm201TcpClient
from pyvm201.protocol import (
    CMD_AUTH_OK,
    CMD_AUTH_REQUIRED,
    CMD_CHANNEL_NAME,
    CMD_STATUS_PUSH,
    build_frame,
)


@pytest.mark.asyncio
async def test_client_updates_state_and_emits_changes() -> None:
    events = []

    async def on_state(state, event) -> None:
        events.append((state, event))

    client = Vm201TcpClient("127.0.0.1", on_state=on_state)
    await client.handle_frame(build_frame(CMD_AUTH_OK), False)
    await client.handle_frame(
        build_frame(CMD_CHANNEL_NAME, b"\x05" + b"Living \x00".ljust(16, b"\x00")),
        False,
    )
    await client.handle_frame(build_frame(CMD_STATUS_PUSH, b"\x01\x02\x01"), False)

    assert client.state.connected
    assert client.state.outputs[0].name == "Living"
    assert client.state.outputs[2].name == "Living"
    assert client.state.outputs[0].is_on
    assert client.state.outputs[1].timer_running
    assert client.state.input_channel.is_active
    assert events[-1][1]["event"] == "vm201_state_changed"
    assert events[-1][1]["changed_relays"] == [1]


@pytest.mark.asyncio
async def test_authentication_rejection_raises() -> None:
    client = Vm201TcpClient("127.0.0.1")

    assert await client.handle_frame(build_frame(CMD_AUTH_REQUIRED), False) is False
    with pytest.raises(Vm201AuthError):
        await client.handle_frame(build_frame(CMD_AUTH_REQUIRED), True)
    assert client.state.auth_mode == "failed"

