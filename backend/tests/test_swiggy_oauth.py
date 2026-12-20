import asyncio
import base64
import hashlib
import socket
from contextlib import asynccontextmanager
from types import SimpleNamespace
from typing import Any

import httpx
import pytest
from mcp.client.auth import OAuthFlowError, OAuthTokenError, PKCEParameters
from mcp.shared.auth import OAuthToken

from app.exceptions.swiggy_exceptions import (
    SwiggyAuthorizationError,
    SwiggyAuthRequiredError,
    SwiggyToolNotAllowedError,
)
from app.integrations.swiggy import client as client_module
from app.integrations.swiggy.client import SwiggyMcpClient, translate_error
from app.integrations.swiggy.oauth import (
    AuthorizationAttempt,
    InMemoryTokenStorage,
    LocalAuthorizationSession,
    SwiggyOAuthProvider,
)

FAKE_AUTH_URL = "https://mcp.swiggy.com/auth/authorize?response_type=code&state=expected-state-123&code_challenge_method=S256"


# Finds a free local port so tests never clash with a real running callback server.
def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("localhost", 0))
        return sock.getsockname()[1]


# Sends one raw GET request to the local callback server and returns the HTTP status code.
async def browser_hits(port: int, query: str, path: str = "/callback") -> int:
    reader, writer = await asyncio.open_connection("localhost", port)
    writer.write(f"GET {path}?{query} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode())
    await writer.drain()
    status_line = (await reader.readline()).decode()
    writer.close()
    return int(status_line.split()[1])


# ---------- PKCE (the SDK generates it; we check it follows S256) ----------


# The verifier is long and random, and the challenge is base64url(sha256(verifier)).
def test_pkce_s256() -> None:
    first, second = PKCEParameters.generate(), PKCEParameters.generate()
    assert 43 <= len(first.code_verifier) <= 128
    assert first.code_verifier != second.code_verifier
    digest = hashlib.sha256(first.code_verifier.encode()).digest()
    assert first.code_challenge == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()


# ---------- State, expiry and replay ----------


# The right state is accepted once.
def test_state_valid() -> None:
    AuthorizationAttempt("abc").validate_and_consume("abc")


# A wrong or missing state is rejected.
@pytest.mark.parametrize("bad_state", ["other", "", None])
def test_state_invalid(bad_state: str | None) -> None:
    with pytest.raises(SwiggyAuthorizationError, match="did not match"):
        AuthorizationAttempt("abc").validate_and_consume(bad_state)


# An attempt older than its lifetime is rejected.
def test_attempt_expired() -> None:
    attempt = AuthorizationAttempt("abc", ttl_seconds=10, started_at=100.0)
    with pytest.raises(SwiggyAuthorizationError, match="expired"):
        attempt.validate_and_consume("abc", now=111.0)


# The same attempt cannot be used twice.
def test_attempt_replay() -> None:
    attempt = AuthorizationAttempt("abc")
    attempt.validate_and_consume("abc")
    with pytest.raises(SwiggyAuthorizationError, match="already used"):
        attempt.validate_and_consume("abc")


# ---------- Local callback session ----------


# A correct callback returns the code and state; the redirect URI is the exact localhost address.
def test_callback_success_and_exact_redirect_uri() -> None:
    async def scenario() -> None:
        shown: list[str] = []
        session = LocalAuthorizationSession(port=free_port(), show_url=shown.append)
        assert session.redirect_uri == f"http://localhost:{session.port}/callback"
        await session.redirect_handler(FAKE_AUTH_URL)
        assert shown == [FAKE_AUTH_URL]
        assert await browser_hits(session.port, "code=fake-code&state=expected-state-123") == 200
        assert await session.callback_handler() == ("fake-code", "expected-state-123")
        await session.close()

    asyncio.run(scenario())


# A callback with the wrong state is refused (400) but does not cancel the real login.
def test_wrong_state_refused_then_real_callback_works() -> None:
    async def scenario() -> None:
        session = LocalAuthorizationSession(port=free_port(), show_url=lambda url: None)
        await session.redirect_handler(FAKE_AUTH_URL)
        assert await browser_hits(session.port, "code=evil&state=wrong") == 400
        assert await browser_hits(session.port, "code=good&state=expected-state-123") == 200
        assert await session.callback_handler() == ("good", "expected-state-123")
        await session.close()

    asyncio.run(scenario())


# Sending the same successful callback a second time is refused and cannot change the result.
def test_replayed_callback_refused() -> None:
    async def scenario() -> None:
        session = LocalAuthorizationSession(port=free_port(), show_url=lambda url: None)
        await session.redirect_handler(FAKE_AUTH_URL)
        assert await browser_hits(session.port, "code=first&state=expected-state-123") == 200
        assert await browser_hits(session.port, "code=second&state=expected-state-123") == 400
        assert await session.callback_handler() == ("first", "expected-state-123")
        await session.close()

    asyncio.run(scenario())


# If Swiggy sends back an authorization error (user said no), the login fails cleanly.
def test_authorization_denied() -> None:
    async def scenario() -> None:
        session = LocalAuthorizationSession(port=free_port(), show_url=lambda url: None)
        await session.redirect_handler(FAKE_AUTH_URL)
        assert await browser_hits(session.port, "error=access_denied&state=expected-state-123") == 400
        with pytest.raises(SwiggyAuthorizationError, match="access_denied"):
            await session.callback_handler()
        await session.close()

    asyncio.run(scenario())


# If nobody comes back to the callback in time, waiting ends with a clear error.
def test_waiting_times_out() -> None:
    async def scenario() -> None:
        session = LocalAuthorizationSession(port=free_port(), ttl_seconds=0.05, show_url=lambda url: None)
        await session.redirect_handler(FAKE_AUTH_URL)
        with pytest.raises(SwiggyAuthorizationError, match="Timed out"):
            await session.callback_handler()
        await session.close()

    asyncio.run(scenario())


# Pages other than /callback are not served.
def test_other_paths_404() -> None:
    async def scenario() -> None:
        session = LocalAuthorizationSession(port=free_port(), show_url=lambda url: None)
        await session.redirect_handler(FAKE_AUTH_URL)
        assert await browser_hits(session.port, "x=1", path="/admin") == 404
        await session.close()

    asyncio.run(scenario())


# ---------- Token isolation and cleanup ----------


# Builds a pretend token (not a real credential).
def fake_token(value: str) -> OAuthToken:
    return OAuthToken(access_token=value, token_type="Bearer")


# Tokens in one login session are invisible to another, and closing a session wipes its tokens.
def test_token_isolation_and_cleanup() -> None:
    async def scenario() -> None:
        session_a = LocalAuthorizationSession(port=free_port())
        session_b = LocalAuthorizationSession(port=free_port())
        assert session_a.storage is not session_b.storage
        await session_a.storage.set_tokens(fake_token("token-a"))
        assert await session_b.storage.get_tokens() is None
        assert (await session_a.storage.get_tokens()).access_token == "token-a"
        await session_a.close()
        assert await session_a.storage.get_tokens() is None
        assert not session_a.storage.holds_tokens

    asyncio.run(scenario())


# Each provider uses its own session's storage.
def test_providers_do_not_share_storage() -> None:
    session_a, session_b = LocalAuthorizationSession(port=1), LocalAuthorizationSession(port=2)
    provider_a = session_a.build_provider("https://mcp.swiggy.com/food")
    provider_b = session_b.build_provider("https://mcp.swiggy.com/food")
    assert provider_a.context.storage is session_a.storage
    assert provider_b.context.storage is session_b.storage
    assert provider_a.context.storage is not provider_b.context.storage


# Registration asks for PKCE-friendly public client settings and only the documented scope.
def test_provider_registration_metadata() -> None:
    session = LocalAuthorizationSession(port=8765)
    metadata = session.build_provider("https://mcp.swiggy.com/food").context.client_metadata
    assert [str(u) for u in metadata.redirect_uris] == ["http://localhost:8765/callback"]
    assert metadata.scope == "mcp:tools"
    assert metadata.token_endpoint_auth_method == "none"
    assert metadata.client_name == "Local Dev MCP Client"


# The token request is sent as JSON (Swiggy's documented format) with the same fields.
def test_token_request_is_json() -> None:
    form_request = httpx.Request(
        "POST", "https://mcp.swiggy.com/auth/token", data={"grant_type": "authorization_code", "code": "c", "code_verifier": "v"}
    )
    json_request = SwiggyOAuthProvider._as_json_request(form_request)
    assert json_request.headers["content-type"] == "application/json"
    assert httpx.Response(200, content=json_request.content).json() == {
        "grant_type": "authorization_code", "code": "c", "code_verifier": "v",
    }


# ---------- MCP client: errors, auth plumbing, read-only list ----------


# SDK OAuth failures become our auth error, and long token-like text is hidden.
def test_oauth_errors_translated_and_redacted() -> None:
    secret_like = "A" * 40
    error = translate_error(OAuthTokenError(f"Token exchange failed (400): {secret_like}"))
    assert isinstance(error, SwiggyAuthRequiredError)
    assert secret_like not in str(error)
    assert isinstance(translate_error(OAuthFlowError("State parameter mismatch")), SwiggyAuthRequiredError)


# A 401 from Swiggy is reported as "authorization required".
def test_http_401_is_auth_error() -> None:
    response = httpx.Response(401, request=httpx.Request("POST", "https://mcp.swiggy.com/food"))
    error = httpx.HTTPStatusError("401", request=response.request, response=response)
    assert isinstance(translate_error(ExceptionGroup("g", [error])), SwiggyAuthRequiredError)


# The OAuth provider is handed to the HTTP transport, and the connection is closed afterwards.
def test_client_passes_auth_to_transport(monkeypatch: pytest.MonkeyPatch) -> None:
    seen: dict[str, Any] = {}

    # Pretend transport that records the arguments it receives.
    @asynccontextmanager
    async def fake_transport(url: str, **kwargs: Any):
        seen.update(kwargs)
        yield (None, None, None)

    # Pretend MCP session.
    class FakeSession:
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            pass

        async def __aenter__(self) -> "FakeSession":
            return self

        async def __aexit__(self, *exc_info: object) -> None:
            seen["session_closed"] = True

        async def initialize(self) -> None:
            return None

        async def list_tools(self) -> SimpleNamespace:
            return SimpleNamespace(tools=[SimpleNamespace(name="search_restaurants")])

    monkeypatch.setattr(client_module, "streamablehttp_client", fake_transport)
    monkeypatch.setattr(client_module, "ClientSession", FakeSession)
    sentinel_auth = httpx.BasicAuth("user", "pass")  # stands in for the OAuth provider

    async def scenario() -> list[str]:
        async with SwiggyMcpClient("https://mcp.swiggy.com/food", 5, auth=sentinel_auth) as mcp_client:
            return await mcp_client.list_tools()

    assert asyncio.run(scenario()) == ["search_restaurants"]
    assert seen["auth"] is sentinel_auth
    assert seen["session_closed"] is True


# Even with OAuth in place, only the three read-only discovery tools can be called.
@pytest.mark.parametrize(
    "tool",
    ["place_food_order", "update_food_cart", "flush_food_cart", "apply_food_coupon", "confirm_order",
     "check_payment_status", "create_address", "delete_address", "report_error"],
)
def test_ordering_tools_still_blocked(tool: str) -> None:
    async def scenario() -> None:
        mcp_client = SwiggyMcpClient("https://mcp.swiggy.com/food", 5, auth=httpx.BasicAuth("a", "b"))
        await mcp_client.call_tool(tool, {})

    with pytest.raises(SwiggyToolNotAllowedError):
        asyncio.run(scenario())


# The storage class really starts empty.
def test_storage_starts_empty() -> None:
    assert not InMemoryTokenStorage().holds_tokens
