from types import SimpleNamespace

import pytest
from yarl import URL

from pyvm201 import Vm201AuthError, Vm201Client, Vm201ConnectionError


class FakeResponse:
    def __init__(self, status: int, body: str, path: str) -> None:
        self.status = status
        self._body = body
        self.request_info = SimpleNamespace(url=URL(path))

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, traceback) -> None:
        return None

    async def text(self, *, errors: str) -> str:
        return self._body


class FakeSession:
    def __init__(self, response: FakeResponse) -> None:
        self.response = response
        self.calls: list[tuple[object, ...]] = []

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        return self.response


class ToggleSession:
    def __init__(self) -> None:
        self.leds = [False] * 8
        self.timers = [False] * 8
        self.calls: list[tuple[str, str]] = []

    def request(self, method, url, **kwargs):
        path = str(url.relative())
        self.calls.append((method, path))
        if path == "/cgi/status.cgi":
            return FakeResponse(200, self._status(), path)
        if path == "/index.html":
            links = "".join(
                (
                    f'<a href="cgi/leds.cgi?led={index}" id="led{index}">x</a>'
                    f'<a href="cgi/timers.cgi?timer={index}" id="timer{index}">x</a>'
                )
                for index in range(8)
            )
            return FakeResponse(200, links, path)
        if path.startswith("/cgi/leds.cgi?led="):
            index = int(path.rsplit("=", 1)[1])
            self.leds[index] = not self.leds[index]
            return FakeResponse(200, "", path)
        if path.startswith("/cgi/timers.cgi?timer="):
            index = int(path.rsplit("=", 1)[1])
            self.timers[index] = not self.timers[index]
            return FakeResponse(200, "", path)
        raise AssertionError(f"Unexpected request: {method} {path}")

    def _status(self) -> str:
        leds = "".join(
            f'<led id="{index}">{int(value)}</led>'
            for index, value in enumerate(self.leds)
        )
        timers = "".join(
            f'<timer id="{index}">{int(value)}</timer>'
            for index, value in enumerate(self.timers)
        )
        return (
            f"<status><leds>{leds}</leds><timers>{timers}</timers>"
            "<input>0</input></status>"
        )


@pytest.mark.asyncio
async def test_client_joins_base_path_and_reuses_basic_auth() -> None:
    session = FakeSession(FakeResponse(200, "<html></html>", "/vm201/"))
    client = Vm201Client(
        session,
        "http://192.0.2.10/vm201",
        "admin",
        "secret",
    )

    await client.async_validate_connection()

    method, url, kwargs = session.calls[0]
    assert method == "GET"
    assert url == URL("http://192.0.2.10/vm201/")
    assert kwargs["auth"].login == "admin"
    assert kwargs["auth"].password == "secret"


@pytest.mark.asyncio
async def test_client_maps_authentication_failures() -> None:
    client = Vm201Client(
        FakeSession(FakeResponse(401, "", "/")),
        "192.0.2.10",
        "admin",
        "wrong",
    )

    with pytest.raises(Vm201AuthError):
        await client.async_validate_connection()


@pytest.mark.asyncio
async def test_client_maps_non_success_status() -> None:
    client = Vm201Client(
        FakeSession(FakeResponse(503, "", "/cgi/status.cgi")),
        "192.0.2.10",
    )

    with pytest.raises(Vm201ConnectionError, match="503"):
        await client.async_validate_connection()


@pytest.mark.asyncio
async def test_relay_switch_is_idempotent_and_verifies_toggle() -> None:
    session = ToggleSession()
    client = Vm201Client(session, "192.0.2.10")

    await client.async_set_output(1, False)
    assert session.calls == [("GET", "/cgi/status.cgi")]

    result = await client.async_set_output(1, True)
    assert session.calls[-3:] == [
        ("GET", "/index.html"),
        ("GET", "/cgi/leds.cgi?led=0"),
        ("GET", "/cgi/status.cgi"),
    ]
    assert result.outputs[0].is_on


@pytest.mark.asyncio
async def test_timer_switch_uses_discovered_status_link() -> None:
    session = ToggleSession()
    client = Vm201Client(session, "192.0.2.10")

    await client.async_set_channel_timer(3, True)

    assert ("GET", "/cgi/timers.cgi?timer=2") in session.calls
