"""Task 09A: reused MCP sessions, one-time tool discovery and the short-lived address-id cache.

Unit tests drive the real PersistentMcpSession and SwiggyConnectionManager with offline fakes (no network).
HTTP tests go through the real API with the fake Swiggy login from test_swiggy_connection.py.
"""

import asyncio
import time
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.config import settings
from app.exceptions.swiggy_exceptions import (
    SwiggyAuthRequiredError,
    SwiggyConnectionRequiredError,
    SwiggyToolError,
    SwiggyToolNotAllowedError,
    SwiggyUnavailableError,
)
from app.integrations.swiggy import connection_manager as manager_module
from app.integrations.swiggy.client import ALLOWED_TOOLS, SwiggyMcpClient
from app.integrations.swiggy.connection_manager import (
    ConnectionStatus,
    SwiggyConnectionManager,
    UserConnection,
    connection_manager,
)
from app.integrations.swiggy.persistent_session import PersistentMcpSession
from test_swiggy_connection import FakeMcp, connect_fully, live_client, make_user  # noqa: F401 (fixture)

MENU_URL = "/api/v1/restaurants/fixture-rest-1/menu"
LOCATION = {"latitude": 28.6, "longitude": 77.0}  # test values only
MENU = {"restaurant": {"id": "fixture-rest-1", "name": "Fixture Kitchen"},
        "categories": [{"title": "Mains", "items": [{"id": "d1", "name": "Dal", "price": 149}]}],
        "page": 1, "pageSize": 5, "totalCategories": 1, "hasMore": False}


# Builds a fictional get_addresses answer whose default address id is the given value.
def addresses(address_id: str) -> dict[str, Any]:
    return {"addresses": [{"id": address_id, "addressLine": "FICTIONAL", "phoneNumber": "0000000000"}],
            "resolution": {"defaultAddressId": address_id}}


# ---------- Offline fakes for the unit tests ----------


# A pretend MCP client that records which task opened and closed it, and answers or fails as told.
class FakeSessionClient:
    instances: list["FakeSessionClient"] = []

    # Remembers how this client should behave ("fail_calls" errors are raised by the next calls, in order).
    def __init__(self, delay: float = 0.0, fail_calls: list[BaseException] | None = None) -> None:
        self.delay = delay
        self.fail_calls = list(fail_calls or [])
        self.calls: list[str] = []
        self.opened_in: asyncio.Task | None = None
        self.closed_in: asyncio.Task | None = None
        self.close_on_failure = True
        self.last_close_error: BaseException | None = None
        FakeSessionClient.instances.append(self)

    # "Opens" the session and remembers the opening task.
    async def __aenter__(self) -> "FakeSessionClient":
        self.opened_in = asyncio.current_task()
        return self

    # "Closes" the session and remembers the closing task.
    async def __aexit__(self, *exc_info: object) -> None:
        self.closed_in = asyncio.current_task()

    # Answers a tool call (after an optional delay), or raises the next prepared error.
    async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        self.calls.append(name)
        await asyncio.sleep(self.delay)
        if self.fail_calls:
            raise self.fail_calls.pop(0)
        return {"tool": name}


# A REAL SwiggyMcpClient whose network session is replaced by an offline stand-in that counts tools/list.
class OfflineMcpClient(SwiggyMcpClient):
    list_tools_requests = 0

    # Instead of connecting, attaches a pretend MCP session (no network).
    async def initialize(self) -> None:
        # Pretends to answer tools/list with every allowed tool plus an ordering tool.
        async def list_tools() -> SimpleNamespace:
            OfflineMcpClient.list_tools_requests += 1
            return SimpleNamespace(tools=[SimpleNamespace(name=n) for n in [*ALLOWED_TOOLS, "place_food_order"]])

        # Pretends to run a tool and returns a structured answer.
        async def call_tool(name: str, arguments: dict, **kwargs: Any) -> SimpleNamespace:
            return SimpleNamespace(isError=False, structuredContent={"data": {"tool": name}})

        self._session = SimpleNamespace(list_tools=list_tools, call_tool=call_tool)  # type: ignore[assignment]


# Makes a connected UserConnection with harmless stand-ins for the OAuth session (must run inside a loop).
def connected(user_id: uuid.UUID | None = None) -> UserConnection:
    # Pretends to wipe tokens / close the login session.
    async def close_login() -> None:
        return None

    login = SimpleNamespace(storage=SimpleNamespace(clear=lambda: None), allow_interactive=False, close=close_login)
    connection = UserConnection(user_id=user_id or uuid.uuid4(), session=login, provider=object())  # type: ignore[arg-type]
    connection.status = ConnectionStatus.CONNECTED
    connection.expires_at = time.monotonic() + 3600
    return connection


# Builds a manager whose shared clients come from the given factory, with one connected student in it.
def manager_with(factory: Any, user_id: uuid.UUID | None = None) -> tuple[SwiggyConnectionManager, UserConnection]:
    manager = SwiggyConnectionManager()
    manager.build_client = lambda provider, timeout: factory()  # type: ignore[method-assign]
    connection = connected(user_id)
    manager._connections[connection.user_id] = connection
    return manager, connection


# Runs one tool call the way a food request does (lock -> shared session -> call).
async def one_request(manager: SwiggyConnectionManager, user_id: uuid.UUID, tool: str = "search_menu") -> dict:
    async with manager.use_client(user_id) as client:
        return await client.call_tool(tool, {})


@pytest.fixture(autouse=True)
def reuse_on(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeSessionClient.instances = []
    OfflineMcpClient.list_tools_requests = 0
    monkeypatch.setattr(settings, "SWIGGY_REUSE_MCP_SESSIONS", True)
    monkeypatch.setattr(settings, "SWIGGY_MCP_SESSION_IDLE_SECONDS", 300.0)
    monkeypatch.setattr(settings, "SWIGGY_ADDRESS_CACHE_SECONDS", 300.0)


# ---------- Unit tests: reuse, discovery, lifecycle ----------


# Three requests use ONE session, opened and closed by the same owner task (never by a request).
def test_session_reused_and_closed_by_its_owner_task() -> None:
    async def scenario() -> None:
        manager, connection = manager_with(FakeSessionClient)
        for _ in range(3):
            assert await one_request(manager, connection.user_id) == {"tool": "search_menu"}
        assert len(FakeSessionClient.instances) == 1
        assert connection.mcp_session is not None and connection.mcp_session.calls_served == 3
        await manager.shutdown()  # application shutdown closes it
        client = FakeSessionClient.instances[0]
        assert client.closed_in is not None and client.closed_in is client.opened_in
        assert client.opened_in is not asyncio.current_task()

    asyncio.run(scenario())


# With the real client code, tools/list is asked ONCE for the session's life, and the allow-list still blocks
# ordering tools before any call (even though the server lists them).
def test_tool_discovery_once_per_session_and_allow_list_kept() -> None:
    async def scenario() -> None:
        session = PersistentMcpSession(lambda: OfflineMcpClient("https://example.invalid/food", 5), 300)
        await session.open()
        for tool in ("search_restaurants", "get_restaurant_menu", "search_menu"):
            assert await session.call_tool(tool, {}) == {"data": {"tool": tool}}
        assert OfflineMcpClient.list_tools_requests == 1
        with pytest.raises(SwiggyToolNotAllowedError):
            await session.call_tool("place_food_order", {})
        assert session.is_usable  # a refused tool does not break the session
        await session.close()
        assert not session.is_usable

    asyncio.run(scenario())


# Concurrent requests from one student share one session; the per-user lock lets one call run at a time.
def test_concurrent_requests_share_one_session_one_at_a_time() -> None:
    async def scenario() -> None:
        running = {"now": 0, "most": 0}

        # A client whose calls track how many run at the same moment.
        class CountingClient(FakeSessionClient):
            async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
                running["now"] += 1
                running["most"] = max(running["most"], running["now"])
                await asyncio.sleep(0.02)
                running["now"] -= 1
                return {"tool": name}

        manager, connection = manager_with(CountingClient)
        results = await asyncio.gather(*(one_request(manager, connection.user_id) for _ in range(5)))
        assert len(results) == 5 and len(FakeSessionClient.instances) == 1
        assert running["most"] == 1
        await manager.shutdown()

    asyncio.run(scenario())


# A cancelled request does not break the session: the next request reuses it.
def test_cancelled_request_keeps_session_usable() -> None:
    async def scenario() -> None:
        manager, connection = manager_with(lambda: FakeSessionClient(delay=0.5))
        slow = asyncio.create_task(one_request(manager, connection.user_id))
        await asyncio.sleep(0.05)
        slow.cancel()
        with pytest.raises(asyncio.CancelledError):
            await slow
        FakeSessionClient.instances[0].delay = 0
        assert await one_request(manager, connection.user_id) == {"tool": "search_menu"}
        assert len(FakeSessionClient.instances) == 1
        await manager.shutdown()

    asyncio.run(scenario())


# An unused session is closed by its owner after the idle time; the next request opens a fresh one.
def test_idle_session_is_closed_and_reopened(monkeypatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_MCP_SESSION_IDLE_SECONDS", 0.1)

    async def scenario() -> None:
        manager, connection = manager_with(FakeSessionClient)
        await one_request(manager, connection.user_id)
        first = connection.mcp_session
        await asyncio.sleep(0.4)
        assert first is not None and not first.is_usable
        assert FakeSessionClient.instances[0].closed_in is FakeSessionClient.instances[0].opened_in
        await one_request(manager, connection.user_id)
        assert len(FakeSessionClient.instances) == 2
        await manager.shutdown()

    asyncio.run(scenario())


# A reused session that turns out stale is replaced and the read-only call is retried ONCE.
def test_stale_reused_session_is_retried_once() -> None:
    async def scenario() -> None:
        made: list[FakeSessionClient] = []

        # Makes a working client and remembers it (the first one is made stale below).
        def factory() -> FakeSessionClient:
            client = FakeSessionClient()
            made.append(client)
            return client

        manager, connection = manager_with(factory)
        await one_request(manager, connection.user_id)
        made[0].fail_calls = [SwiggyUnavailableError("Swiggy returned a protocol error")]
        assert await one_request(manager, connection.user_id) == {"tool": "search_menu"}
        assert len(made) == 2 and made[0].closed_in is made[0].opened_in
        await manager.shutdown()

    asyncio.run(scenario())


# A FRESH session that fails is not retried (no loop of reconnects).
def test_fresh_session_failure_is_not_retried() -> None:
    async def scenario() -> None:
        manager, connection = manager_with(lambda: FakeSessionClient(fail_calls=[SwiggyUnavailableError("down")]))
        with pytest.raises(SwiggyUnavailableError):
            await one_request(manager, connection.user_id)
        assert len(FakeSessionClient.instances) == 1 and connection.mcp_session is None

    asyncio.run(scenario())


# When the connection breaks underneath (the SDK cancels the owner task), a waiting request gets the REAL
# reason found while closing (here: the login expired) at once, instead of waiting for its timeout.
def test_owner_failure_reaches_waiting_request_quickly() -> None:
    async def scenario() -> None:
        # A client whose call "breaks the transport": the owner task is cancelled and closing reveals a 401.
        class BreakingClient(FakeSessionClient):
            async def call_tool(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
                self.last_close_error = SwiggyAuthRequiredError("Swiggy requires a valid access token")
                assert self.opened_in is not None
                self.opened_in.cancel()
                await asyncio.sleep(10)
                return {}

        manager, connection = manager_with(BreakingClient)
        started = time.monotonic()
        with pytest.raises(SwiggyAuthRequiredError):
            await one_request(manager, connection.user_id)
        assert time.monotonic() - started < 2
        client = FakeSessionClient.instances[0]
        assert client.closed_in is client.opened_in and connection.mcp_session is None

    asyncio.run(scenario())


# Expiry and disconnect close the session (through its owner) and forget the cached address id.
def test_expiry_and_disconnect_close_session_and_forget_address() -> None:
    async def scenario() -> None:
        manager, connection = manager_with(FakeSessionClient)
        await one_request(manager, connection.user_id)
        connection.remember_address_id("addr-1")
        connection.expires_at = time.monotonic() - 1  # the local session lifetime is over
        with pytest.raises(SwiggyConnectionRequiredError):
            await one_request(manager, connection.user_id)
        await asyncio.sleep(0.05)
        assert connection.status == ConnectionStatus.EXPIRED and connection.mcp_session is None
        assert connection.address_id is None
        assert FakeSessionClient.instances[0].closed_in is FakeSessionClient.instances[0].opened_in

        manager2, connection2 = manager_with(FakeSessionClient)
        await one_request(manager2, connection2.user_id)
        connection2.remember_address_id("addr-2")
        await manager2.disconnect(connection2.user_id)
        assert connection2.mcp_session is None and connection2.address_id is None
        assert FakeSessionClient.instances[1].closed_in is not None

    asyncio.run(scenario())


# Two students never share a session or a cached address id.
def test_two_students_have_separate_sessions_and_address_ids() -> None:
    async def scenario() -> None:
        manager, first = manager_with(FakeSessionClient)
        second = connected()
        manager._connections[second.user_id] = second
        await one_request(manager, first.user_id)
        await one_request(manager, second.user_id)
        assert first.mcp_session is not second.mcp_session and len(FakeSessionClient.instances) == 2
        first.remember_address_id("addr-first")
        assert second.cached_address_id() is None
        await manager.shutdown()

    asyncio.run(scenario())


# The cached address id expires after the configured time, and 0 switches the cache off.
def test_address_cache_expiry_and_switch(monkeypatch) -> None:
    async def scenario() -> None:
        connection = connected()
        connection.remember_address_id("addr-1")
        assert connection.cached_address_id() == "addr-1"
        connection.address_saved_at -= settings.SWIGGY_ADDRESS_CACHE_SECONDS + 1
        assert connection.cached_address_id() is None
        monkeypatch.setattr(settings, "SWIGGY_ADDRESS_CACHE_SECONDS", 0)
        connection.remember_address_id("addr-2")
        assert connection.cached_address_id() is None

    asyncio.run(scenario())


# With reuse switched off, every request opens and closes its own client (the original behaviour).
def test_reuse_switch_off_restores_one_client_per_request(monkeypatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_REUSE_MCP_SESSIONS", False)

    async def scenario() -> None:
        manager, connection = manager_with(FakeSessionClient)
        for _ in range(2):
            await one_request(manager, connection.user_id)
        assert len(FakeSessionClient.instances) == 2 and connection.mcp_session is None
        assert all(c.closed_in is not None for c in FakeSessionClient.instances)

    asyncio.run(scenario())


# ---------- HTTP tests through the real API (fake Swiggy login) ----------


# Counts how often the fake MCP client was opened and closed, so reuse is visible through the API.
@pytest.fixture()
def counted_fake(monkeypatch: pytest.MonkeyPatch, live_client):  # noqa: F811 (fixture from test_swiggy_connection)
    counts = {"opened": 0, "closed": 0}

    # FakeMcp that counts opens and closes.
    class CountedFakeMcp(FakeMcp):
        async def __aenter__(self) -> "CountedFakeMcp":
            counts["opened"] += 1
            return await super().__aenter__()

        async def __aexit__(self, *exc_info: object) -> None:
            counts["closed"] += 1
            await super().__aexit__(*exc_info)

    monkeypatch.setattr(manager_module, "SwiggyMcpClient", CountedFakeMcp)
    return counts


# Through the API: several menu requests reuse one session, and get_addresses is asked only once.
def test_api_menu_requests_reuse_session_and_address(live_client, counted_fake, campus) -> None:  # noqa: F811
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    opened_by_login = counted_fake["opened"]
    FakeMcp.handlers = {"get_addresses": addresses("addr-1"), "get_restaurant_menu": MENU}
    for _ in range(3):
        assert live_client.get(MENU_URL, params=LOCATION, headers=headers).status_code == 200
    assert counted_fake["opened"] - opened_by_login == 1  # one reused session for all three requests
    tools = [name for name, _ in FakeMcp.arguments]
    assert tools.count("get_addresses") == 1 and tools.count("get_restaurant_menu") == 3
    menu_args = [args for name, args in FakeMcp.arguments if name == "get_restaurant_menu"]
    assert all(args["addressId"] == "addr-1" and "latitude" not in args for args in menu_args)


# Through the API: an expired cached address id is read again from Swiggy.
def test_api_address_cache_expires(live_client, counted_fake, campus) -> None:  # noqa: F811
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    FakeMcp.handlers = {"get_addresses": addresses("addr-1"), "get_restaurant_menu": MENU}
    live_client.get(MENU_URL, params=LOCATION, headers=headers)
    connection_manager._connections[uuid.UUID(user_id)].address_saved_at -= settings.SWIGGY_ADDRESS_CACHE_SECONDS + 1
    live_client.get(MENU_URL, params=LOCATION, headers=headers)
    assert [name for name, _ in FakeMcp.arguments].count("get_addresses") == 2


# Through the API: if Swiggy rejects the CACHED address id, it is dropped, read again, and the menu still loads.
def test_api_rejected_cached_address_is_refreshed(live_client, counted_fake, campus) -> None:  # noqa: F811
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    FakeMcp.handlers = {"get_addresses": addresses("addr-old"), "get_restaurant_menu": MENU}
    assert live_client.get(MENU_URL, params=LOCATION, headers=headers).status_code == 200

    # The student changed their default address in the Swiggy app: the old id is now refused.
    def menu_handler(arguments: dict[str, Any]) -> dict[str, Any]:
        if arguments["addressId"] == "addr-old":
            raise SwiggyToolError("Swiggy could not complete the request: Invalid addressId")
        return MENU

    FakeMcp.handlers = {"get_addresses": addresses("addr-new"), "get_restaurant_menu": menu_handler}
    FakeMcp.arguments = []
    response = live_client.get(MENU_URL, params=LOCATION, headers=headers)
    assert response.status_code == 200
    assert [(name, args.get("addressId")) for name, args in FakeMcp.arguments] == [
        ("get_restaurant_menu", "addr-old"), ("get_addresses", None), ("get_restaurant_menu", "addr-new"),
    ]
    assert connection_manager._connections[uuid.UUID(user_id)].address_id == "addr-new"
    assert "addr-new" not in response.text and "addr-old" not in response.text


# Through the API: disconnecting closes the reused session and forgets the address id; reconnecting starts fresh.
def test_api_disconnect_clears_session_and_address(live_client, counted_fake, campus) -> None:  # noqa: F811
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    FakeMcp.handlers = {"get_addresses": addresses("addr-1"), "get_restaurant_menu": MENU}
    live_client.get(MENU_URL, params=LOCATION, headers=headers)
    closed_before = counted_fake["closed"]
    assert live_client.delete("/api/v1/swiggy/connection", headers=headers).status_code == 200
    assert counted_fake["closed"] > closed_before
    assert uuid.UUID(user_id) not in connection_manager._connections
    assert live_client.get(MENU_URL, params=LOCATION, headers=headers).status_code == 403
    connect_fully(live_client, headers)
    FakeMcp.arguments = []
    assert live_client.get(MENU_URL, params=LOCATION, headers=headers).status_code == 200
    assert [name for name, _ in FakeMcp.arguments][0] == "get_addresses"  # nothing cached from before


# Through the API: two students each get their own session with their own token, and their own address ids.
def test_api_two_students_isolated(live_client, counted_fake, campus) -> None:  # noqa: F811
    headers_a, user_a = make_user(live_client, campus)
    headers_b, user_b = make_user(live_client, campus)
    connect_fully(live_client, headers_a)
    connect_fully(live_client, headers_b)
    FakeMcp.handlers = {"get_addresses": addresses("addr-a"), "get_restaurant_menu": MENU}
    FakeMcp.calls = []
    live_client.get(MENU_URL, params=LOCATION, headers=headers_a)
    FakeMcp.handlers = {"get_addresses": addresses("addr-b"), "get_restaurant_menu": MENU}
    live_client.get(MENU_URL, params=LOCATION, headers=headers_b)
    conn_a = connection_manager._connections[uuid.UUID(user_a)]
    conn_b = connection_manager._connections[uuid.UUID(user_b)]
    assert conn_a.mcp_session is not conn_b.mcp_session
    assert (conn_a.address_id, conn_b.address_id) == ("addr-a", "addr-b")
    tokens_by_call = {token for _, token in FakeMcp.calls}
    assert len(tokens_by_call) == 2  # each student's calls used that student's own token
