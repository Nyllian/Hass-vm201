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
