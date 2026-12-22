import socket
import time
import uuid
from collections.abc import Generator
from types import SimpleNamespace
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from fastapi.testclient import TestClient
from mcp.shared.auth import OAuthToken

from conftest import register_verified
from app.core.config import settings
from app.core.database import get_db
from app.exceptions.swiggy_exceptions import SwiggyAuthRequiredError
from app.integrations.swiggy import connection_manager as manager_module
from app.integrations.swiggy.client import ALLOWED_TOOLS
from app.integrations.swiggy.connection_manager import connection_manager
from app.main import app
from app.models import Campus

PASSWORD = "correct-horse-battery-staple"
LOCATION = {"latitude": 28.6, "longitude": 77.0}  # test values only

# Fictional response in the same SHAPE the real Swiggy search returned (no "data" wrapper).
UNWRAPPED_SEARCH = {
    "restaurants": [
        {"id": "fixture-rest-1", "name": "Fixture Kitchen", "cuisines": ["Thali"], "avgRating": 4.1,
         "availabilityStatus": "OPEN", "totalRatings": 120},
        {"id": "fixture-rest-2", "name": "Fixture Cafe", "cuisines": ["Cafe"], "availabilityStatus": "CLOSED"},
    ],
    "dishes": [],
    "hasMore": True,
    "nextOffset": 10,
    "query": "thali",
    "total": 2,
    "totalDishes": 0,
    "totalRestaurants": 2,
}


# A pretend MCP client. When no tokens exist it acts like the SDK's login (redirect -> callback -> tokens);
# afterwards it answers tool calls with a prepared payload. Class attributes are reset for every test.
class FakeMcp:
    payload: dict[str, Any] = UNWRAPPED_SEARCH
    call_error: Exception | None = None
    login_error: Exception | None = None
    calls: list[tuple[str, str]] = []  # (tool name, token that was used)
    handlers: dict[str, Any] = {}  # optional per-tool answers: a dict, or a function(arguments) -> dict
    arguments: list[tuple[str, dict[str, Any]]] = []  # (tool name, arguments it was called with)

    # Remembers the OAuth provider it was given.
    def __init__(self, url: str, timeout_seconds: float, access_token: str | None = None, auth: Any = None) -> None:
        self.auth = auth

    # Logs in (if there are no tokens yet) the way the SDK does it, using our real callback handlers.
    async def __aenter__(self) -> "FakeMcp":
        storage = self.auth.context.storage
        if await storage.get_tokens() is None:
            if FakeMcp.login_error:
                raise FakeMcp.login_error
            state = uuid.uuid4().hex
            await self.auth.context.redirect_handler(f"https://mcp.swiggy.com/auth/authorize?state={state}&code_challenge_method=S256")
            _, returned_state = await self.auth.context.callback_handler()
            assert returned_state == state
            await storage.set_tokens(OAuthToken(access_token=f"fake-token-{state}", token_type="Bearer"))
        return self

    async def __aexit__(self, *exc_info: object) -> None:
        return None

    # Pretends to list the tools Swiggy offers.
    async def list_tools(self) -> list[str]:
        return ["search_restaurants", "get_restaurant_menu", "search_menu"]

    # Records which tool and which user's token was used, then answers or fails as prepared.
    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        tokens = await self.auth.context.storage.get_tokens()
        if FakeMcp.call_error:
            raise FakeMcp.call_error
        FakeMcp.calls.append((name, tokens.access_token if tokens else ""))
        FakeMcp.arguments.append((name, arguments))
        if name in FakeMcp.handlers:
            handler = FakeMcp.handlers[name]
            return handler(arguments) if callable(handler) else handler
        return FakeMcp.payload


# Finds a free local port for the callback listener.
def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("localhost", 0))
        return sock.getsockname()[1]


# Sends a plain browser-style GET to the callback listener and returns the HTTP status code.
def browser_hit(port: int, query: str) -> int:
    with socket.create_connection(("localhost", port), timeout=5) as sock:
        sock.sendall(f"GET /callback?{query} HTTP/1.1\r\nHost: localhost\r\n\r\n".encode())
        return int(sock.recv(200).decode().split()[1])


# True if nothing is listening on the port any more (the callback listener was closed).
def port_is_free(port: int) -> bool:
    try:
        with socket.create_connection(("localhost", port), timeout=0.5):
            return False
    except OSError:
        return True


# A test client that keeps ONE event loop alive (needed for background login tasks), in live mode,
# with the fake MCP client and a free callback port.
@pytest.fixture()
def live_client(db_session, monkeypatch) -> Generator[TestClient, None, None]:
    FakeMcp.payload, FakeMcp.call_error, FakeMcp.login_error, FakeMcp.calls = UNWRAPPED_SEARCH, None, None, []
    FakeMcp.handlers, FakeMcp.arguments = {}, []
    monkeypatch.setattr(manager_module, "SwiggyMcpClient", FakeMcp)
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "live")
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "SWIGGY_OAUTH_CALLBACK_PORT", free_port())
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()


# Registers and logs in a new NSUT Bites user; returns (headers, user_id).
def make_user(client: TestClient, campus: Campus) -> tuple[dict[str, str], str]:
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    register_verified(client, campus, email=email, password=PASSWORD)  # start -> emailed code -> verify
    token = client.post("/api/v1/auth/login", json={"email": email, "password": PASSWORD}).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    return headers, client.get("/api/v1/users/me", headers=headers).json()["id"]


# Waits (briefly) until the user's Swiggy status reaches the wanted value, and returns the status body.
def wait_for_status(client: TestClient, headers: dict, wanted: str) -> dict:
    for _ in range(60):
        body = client.get("/api/v1/swiggy/status", headers=headers).json()
        if body["status"] == wanted:
            return body
        time.sleep(0.05)
    raise AssertionError(f"status never became {wanted}; last was {body['status']}")


# Starts a connection and returns (authorization_url, state taken from that URL).
def start_connect(client: TestClient, headers: dict) -> tuple[str, str]:
    response = client.post("/api/v1/swiggy/connect", headers=headers)
    assert response.status_code == 200, response.text
    url = response.json()["authorization_url"]
    return url, parse_qs(urlsplit(url).query)["state"][0]


# Connects a user fully (start + correct browser callback) and waits until connected.
def connect_fully(client: TestClient, headers: dict) -> None:
    _, state = start_connect(client, headers)
    assert browser_hit(settings.SWIGGY_OAUTH_CALLBACK_PORT, f"code=fake-code&state={state}") == 200
    wait_for_status(client, headers, "connected")


# ---------- Connect / status ----------


# Without the NSUT Bites login nothing under /swiggy works.
def test_unauthenticated_users_blocked(live_client: TestClient) -> None:
    assert live_client.post("/api/v1/swiggy/connect").status_code == 401
    assert live_client.get("/api/v1/swiggy/status").status_code == 401
    assert live_client.delete("/api/v1/swiggy/connection").status_code == 401


# A logged-in user can start a connection; the response has a URL but never tokens or secrets.
def test_connect_returns_safe_url(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    response = live_client.post("/api/v1/swiggy/connect", headers=headers)
    body = response.json()
    assert response.status_code == 200
    assert body["status"] == "pending" and body["expires_in"] > 0
    assert body["authorization_url"].startswith("https://mcp.swiggy.com/")
    assert set(body) == {"status", "authorization_url", "expires_in"}
    assert "token" not in response.text.lower().replace("authorization_url", "")


# Pending -> connected works, and the browser callback needs no NSUT Bites JWT.
def test_pending_then_connected(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    assert live_client.get("/api/v1/swiggy/status", headers=headers).json()["status"] == "disconnected"
    _, state = start_connect(live_client, headers)
    status = live_client.get("/api/v1/swiggy/status", headers=headers).json()
    assert status["status"] == "pending" and status["connected"] is False
    assert browser_hit(settings.SWIGGY_OAUTH_CALLBACK_PORT, f"code=fake-code&state={state}") == 200  # no JWT used
    status = wait_for_status(live_client, headers, "connected")
    assert status["connected"] is True
    assert port_is_free(settings.SWIGGY_OAUTH_CALLBACK_PORT)  # listener closed after success


# The callback listener only accepts connections from this computer (loopback addresses).
def test_listener_is_loopback_only(live_client, campus) -> None:
    headers, user_id = make_user(live_client, campus)
    start_connect(live_client, headers)
    session = connection_manager._connections[uuid.UUID(user_id)].session
    hosts = {sock.getsockname()[0] for sock in session._server.sockets}
    assert hosts <= {"127.0.0.1", "::1"}


# Asking to connect twice while pending gives the same login link (no second attempt).
def test_connect_twice_is_idempotent(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    first_url, _ = start_connect(live_client, headers)
    second_url, _ = start_connect(live_client, headers)
    assert first_url == second_url


# Connecting is refused outside local development.
def test_connect_refused_outside_development(live_client, campus, monkeypatch) -> None:
    headers, _ = make_user(live_client, campus)
    monkeypatch.setattr(settings, "ENVIRONMENT", "production")
    assert live_client.post("/api/v1/swiggy/connect", headers=headers).status_code == 403


# If Swiggy rejects the registration/redirect, connect says so and leaves nothing behind.
def test_connect_failure_is_reported(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    FakeMcp.login_error = SwiggyAuthRequiredError("Swiggy authorization failed: redirect not allowed")
    response = live_client.post("/api/v1/swiggy/connect", headers=headers)
    assert response.status_code == 502
    assert "redirect not allowed" in response.json()["detail"]
    assert live_client.get("/api/v1/swiggy/status", headers=headers).json()["status"] == "disconnected"
    assert connection_manager._pending_user is None


# ---------- State, expiry, concurrency ----------


# A callback with the wrong state is refused, and the real login can still finish.
def test_mismatched_state_rejected(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    _, state = start_connect(live_client, headers)
    port = settings.SWIGGY_OAUTH_CALLBACK_PORT
    assert browser_hit(port, "code=evil&state=not-the-state") == 400
    assert live_client.get("/api/v1/swiggy/status", headers=headers).json()["status"] == "pending"
    assert browser_hit(port, f"code=good&state={state}") == 200
    wait_for_status(live_client, headers, "connected")


# A callback that arrives after the attempt expired is refused, and the login fails safely.
def test_expired_callback_rejected(live_client, campus) -> None:
    headers, user_id = make_user(live_client, campus)
    _, state = start_connect(live_client, headers)
    connection_manager._connections[uuid.UUID(user_id)].session.attempt.started_at -= 10_000
    assert browser_hit(settings.SWIGGY_OAUTH_CALLBACK_PORT, f"code=late&state={state}") == 400
    body = wait_for_status(live_client, headers, "failed")
    assert "expired" in body["message"]
    assert connection_manager._pending_user is None


# Using the same callback twice is refused.
def test_replayed_callback_rejected(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    _, state = start_connect(live_client, headers)
    port = settings.SWIGGY_OAUTH_CALLBACK_PORT
    assert browser_hit(port, f"code=first&state={state}") == 200
    wait_for_status(live_client, headers, "connected")
    assert port_is_free(port)  # listener is gone, so a replay cannot even connect


# If the user declines on Swiggy's page, the connection becomes "failed".
def test_user_denied_authorization(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    _, state = start_connect(live_client, headers)
    assert browser_hit(settings.SWIGGY_OAUTH_CALLBACK_PORT, f"error=access_denied&state={state}") == 400
    assert "access_denied" in wait_for_status(live_client, headers, "failed")["message"]


# A second student cannot start a login while the first one is pending (one callback port).
def test_concurrent_attempts_conflict(live_client, campus) -> None:
    headers_a, _ = make_user(live_client, campus)
    headers_b, _ = make_user(live_client, campus)
    _, state = start_connect(live_client, headers_a)
    response = live_client.post("/api/v1/swiggy/connect", headers=headers_b)
    assert response.status_code == 409
    # After A finishes, B can connect.
    assert browser_hit(settings.SWIGGY_OAUTH_CALLBACK_PORT, f"code=c&state={state}") == 200
    wait_for_status(live_client, headers_a, "connected")
    assert live_client.post("/api/v1/swiggy/connect", headers=headers_b).status_code == 200


# ---------- Live food queries ----------

SEARCH = "/api/v1/restaurants/search"


# Without a connection, live food queries are refused with a clear code.
def test_disconnected_user_cannot_query_live(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    response = live_client.get(SEARCH, params={"query": "thali", **LOCATION}, headers=headers)
    assert response.status_code == 403
    assert response.json()["detail"]["code"] == "SWIGGY_CONNECTION_REQUIRED"
    assert FakeMcp.calls == []


# A connected user gets live data, and the unwrapped Swiggy response shape is parsed correctly.
def test_connected_user_queries_live(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    response = live_client.get(SEARCH, params={"query": "thali", **LOCATION}, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data_source"] == "swiggy_live"
    first = body["restaurants"][0]
    assert (first["restaurant_id"], first["name"], first["rating"], first["availability_status"]) == (
        "fixture-rest-1", "Fixture Kitchen", 4.1, "OPEN")
    assert body["restaurants"][1]["rating"] is None  # missing optional value stays null
    assert (body["has_more"], body["next_offset"], body["total_restaurants"]) == (True, 10, 2)


# A response that DOES have the documented "data" wrapper is parsed too.
def test_wrapped_response_also_parsed(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    FakeMcp.payload = {"data": UNWRAPPED_SEARCH}
    body = live_client.get(SEARCH, params={"query": "thali", **LOCATION}, headers=headers).json()
    assert body["restaurants"][0]["restaurant_id"] == "fixture-rest-1"


# Menu and dish search also use the student's own connection and keep prices exactly as sent.
def test_menu_and_dish_search_live(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    FakeMcp.handlers["get_addresses"] = {"addresses": [{"id": "addr-1"}], "resolution": {"defaultAddressId": "addr-1"}}
    FakeMcp.payload = {"restaurant": {"id": "fixture-rest-1", "name": "Fixture Kitchen"},
                       "categories": [{"title": "Mains", "items": [{"id": "d1", "name": "Dal", "price": 149}]}],
                       "page": 1, "pageSize": 5, "totalCategories": 1, "hasMore": False}
    menu = live_client.get("/api/v1/restaurants/fixture-rest-1/menu", params=LOCATION, headers=headers)
    assert menu.status_code == 200 and menu.json()["categories"][0]["items"][0]["price"] == 149
    menu_arguments = [args for name, args in FakeMcp.arguments if name == "get_restaurant_menu"]
    assert menu_arguments == [{"restaurantId": "fixture-rest-1", "addressId": "addr-1", "page": 1, "pageSize": 5}]
    FakeMcp.payload = {"items": [{"menu_item_id": "d1", "name": "Dal", "price": 149}], "totalItems": 1, "hasMore": False}
    dishes = live_client.get("/api/v1/menu/search", params={"query": "dal", **LOCATION}, headers=headers)
    assert dishes.status_code == 200 and dishes.json()["data_source"] == "swiggy_live"
    assert {name for name, _ in FakeMcp.calls} <= set(ALLOWED_TOOLS)  # only read-only discovery tools were used


# Students never share Swiggy sessions: each query uses only that student's own token.
def test_users_are_isolated(live_client, campus) -> None:
    headers_a, _ = make_user(live_client, campus)
    headers_b, _ = make_user(live_client, campus)
    connect_fully(live_client, headers_a)
    assert live_client.get("/api/v1/swiggy/status", headers=headers_b).json()["status"] == "disconnected"
    assert live_client.get(SEARCH, params={"query": "x", **LOCATION}, headers=headers_b).status_code == 403
    connect_fully(live_client, headers_b)
    live_client.get(SEARCH, params={"query": "x", **LOCATION}, headers=headers_a)
    live_client.get(SEARCH, params={"query": "x", **LOCATION}, headers=headers_b)
    token_a, token_b = FakeMcp.calls[0][1], FakeMcp.calls[1][1]
    assert token_a != token_b and token_a and token_b


# If Swiggy rejects the saved login, the connection becomes "expired", tokens are wiped, and no new browser login starts.
def test_expired_provider_token_handled(live_client, campus) -> None:
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    storage = connection_manager._connections[uuid.UUID(user_id)].session.storage
    FakeMcp.call_error = SwiggyAuthRequiredError("Swiggy rejected the token")
    response = live_client.get(SEARCH, params={"query": "x", **LOCATION}, headers=headers)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "SWIGGY_CONNECTION_REQUIRED"
    assert live_client.get("/api/v1/swiggy/status", headers=headers).json()["status"] == "expired"
    assert not storage.holds_tokens
    assert connection_manager._pending_user is None  # no interactive login was started by the query
    assert port_is_free(settings.SWIGGY_OAUTH_CALLBACK_PORT)


# When the local session lifetime ends, the connection expires and live queries are refused.
def test_session_lifetime_expiry(live_client, campus) -> None:
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    connection_manager._connections[uuid.UUID(user_id)].expires_at = time.monotonic() - 1
    assert live_client.get("/api/v1/swiggy/status", headers=headers).json()["status"] == "expired"
    assert live_client.get(SEARCH, params={"query": "x", **LOCATION}, headers=headers).status_code == 403
    # An expired student can connect again.
    connect_fully(live_client, headers)


# ---------- Disconnect and shutdown ----------


# Disconnecting clears local credentials and does NOT touch Swiggy unless asked.
def test_disconnect_clears_local_credentials(live_client, campus, monkeypatch) -> None:
    revoked: list[str] = []

    # Records revoke calls instead of contacting Swiggy.
    async def fake_revoke(token: str) -> bool:
        revoked.append(token)
        return True

    monkeypatch.setattr(manager_module, "revoke_at_swiggy", fake_revoke)
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    storage = connection_manager._connections[uuid.UUID(user_id)].session.storage
    response = live_client.delete("/api/v1/swiggy/connection", headers=headers)
    assert response.status_code == 200
    assert response.json()["provider_session_revoked"] is False and revoked == []
    assert "not ended" in response.json()["message"]
    assert not storage.holds_tokens
    assert live_client.get("/api/v1/swiggy/status", headers=headers).json()["status"] == "disconnected"
    assert live_client.get(SEARCH, params={"query": "x", **LOCATION}, headers=headers).status_code == 403


# Ending the Swiggy session happens only when the student explicitly asks for it.
def test_disconnect_with_provider_revocation(live_client, campus, monkeypatch) -> None:
    revoked: list[str] = []

    # Records revoke calls instead of contacting Swiggy.
    async def fake_revoke(token: str) -> bool:
        revoked.append(token)
        return True

    monkeypatch.setattr(manager_module, "revoke_at_swiggy", fake_revoke)
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    response = live_client.delete("/api/v1/swiggy/connection", params={"revoke_at_swiggy": True}, headers=headers)
    assert response.json()["provider_session_revoked"] is True and len(revoked) == 1


# Disconnecting during a pending login cancels it, closes the listener and frees the slot for others.
def test_disconnect_cancels_pending_attempt(live_client, campus) -> None:
    headers_a, user_a = make_user(live_client, campus)
    headers_b, _ = make_user(live_client, campus)
    start_connect(live_client, headers_a)
    assert live_client.delete("/api/v1/swiggy/connection", headers=headers_a).status_code == 200
    assert port_is_free(settings.SWIGGY_OAUTH_CALLBACK_PORT)
    assert connection_manager._pending_user is None
    assert uuid.UUID(user_a) not in connection_manager._connections
    assert live_client.post("/api/v1/swiggy/connect", headers=headers_b).status_code == 200


# One student's disconnect never affects another student's connection.
def test_disconnect_only_affects_own_connection(live_client, campus) -> None:
    headers_a, _ = make_user(live_client, campus)
    headers_b, _ = make_user(live_client, campus)
    connect_fully(live_client, headers_a)
    connect_fully(live_client, headers_b)
    live_client.delete("/api/v1/swiggy/connection", headers=headers_a)
    assert live_client.get("/api/v1/swiggy/status", headers=headers_b).json()["status"] == "connected"


# App shutdown cancels a pending login, closes the listener and wipes every session.
def test_shutdown_cleans_up(db_session, monkeypatch, campus) -> None:
    FakeMcp.payload, FakeMcp.call_error, FakeMcp.login_error, FakeMcp.calls = UNWRAPPED_SEARCH, None, None, []
    port = free_port()
    monkeypatch.setattr(manager_module, "SwiggyMcpClient", FakeMcp)
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "live")
    monkeypatch.setattr(settings, "ENVIRONMENT", "development")
    monkeypatch.setattr(settings, "SWIGGY_OAUTH_CALLBACK_PORT", port)
    app.dependency_overrides[get_db] = lambda: db_session
    with TestClient(app) as test_client:
        headers, _ = make_user(test_client, campus)
        start_connect(test_client, headers)
        assert not port_is_free(port)
    app.dependency_overrides.clear()
    assert connection_manager._connections == {} and connection_manager._pending_user is None
    assert port_is_free(port)


# ---------- Mode and restrictions ----------


# Mock mode keeps working without any Swiggy connection.
def test_mock_mode_needs_no_connection(live_client, campus, monkeypatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "mock")
    headers, _ = make_user(live_client, campus)
    response = live_client.get(SEARCH, params={"query": "biryani", **LOCATION}, headers=headers)
    assert response.status_code == 200 and response.json()["data_source"] == "mock"


# Only read-only tools are allowed (discovery + order history); no cart, order, payment or address-changing tools.
def test_only_read_only_tools_allowed() -> None:
    assert ALLOWED_TOOLS == {"search_restaurants", "get_restaurant_menu", "search_menu",
                             "get_addresses", "get_food_orders", "get_food_order_details"}


# Responses of the connection API never contain tokens, codes or verifiers.
def test_no_secrets_in_responses(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    texts = [
        live_client.get("/api/v1/swiggy/status", headers=headers).text,
        live_client.delete("/api/v1/swiggy/connection", headers=headers).text,
    ]
    for text in texts:
        assert "fake-token" not in text and "fake-code" not in text and "verifier" not in text.lower()
