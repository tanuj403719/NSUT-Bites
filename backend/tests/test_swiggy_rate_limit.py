"""Task 09B phase 1: Swiggy rate limits (HTTP 429 and the MCP equivalent, JSON-RPC -32000).

Everything here uses FAKE provider errors: no request is ever sent to Swiggy and no live login is made.
"""

import asyncio
import uuid
from email.utils import format_datetime
from datetime import datetime, timedelta, timezone
from types import SimpleNamespace

import httpx
import pytest
from mcp.shared.exceptions import McpError
from mcp.types import ErrorData

from app.core.config import settings
from app.exceptions.swiggy_exceptions import (
    SwiggyRateLimitError,
    SwiggyToolError,
    SwiggyUnavailableError,
)
from app.integrations.swiggy.client import SwiggyMcpClient, parse_retry_after, translate_error
from app.integrations.swiggy.connection_manager import bounded_cooldown_seconds, connection_manager
from app.services.campus_find_service import _reason_for_provider_error
from test_swiggy_connection import FakeMcp, connect_fully, live_client, make_user  # noqa: F401 (fixture)
from test_swiggy_session_reuse import FakeSessionClient, manager_with, one_request

SEARCH_URL = "/api/v1/restaurants/search"
SEARCH_PARAMS = {"query": "dosa", "latitude": 28.6, "longitude": 77.0}  # test values only


# Builds a fake httpx error for an HTTP status (with optional headers), exactly like the SDK would raise.
def http_error(status: int, headers: dict[str, str] | None = None) -> httpx.HTTPStatusError:
    request = httpx.Request("POST", "https://mcp.example.invalid/food")
    response = httpx.Response(status, headers=headers or {}, request=request)
    return httpx.HTTPStatusError(f"HTTP {status}", request=request, response=response)


# Builds a fake JSON-RPC error from the MCP layer.
def rpc_error(code: int, message: str) -> McpError:
    return McpError(ErrorData(code=code, message=message))


# Fixed, predictable cooldown limits for every test, and no cooldown left behind on the shared manager.
@pytest.fixture(autouse=True)
def cooldown_settings(monkeypatch: pytest.MonkeyPatch):
    FakeSessionClient.instances = []
    monkeypatch.setattr(settings, "SWIGGY_REUSE_MCP_SESSIONS", True)
    monkeypatch.setattr(settings, "SWIGGY_RATE_LIMIT_DEFAULT_COOLDOWN_SECONDS", 120)
    monkeypatch.setattr(settings, "SWIGGY_RATE_LIMIT_MIN_COOLDOWN_SECONDS", 15)
    monkeypatch.setattr(settings, "SWIGGY_RATE_LIMIT_MAX_COOLDOWN_SECONDS", 1800)
    yield
    connection_manager._user_cooldown_until.clear()
    connection_manager._aggregate_cooldown_until = 0.0


# ---------- Detecting a rate limit ----------


# HTTP 429 becomes SwiggyRateLimitError and keeps a seconds Retry-After.
def test_http_429_with_seconds_retry_after() -> None:
    error = translate_error(http_error(429, {"Retry-After": "42"}))
    assert isinstance(error, SwiggyRateLimitError)
    assert error.retry_after_seconds == 42
    assert "429" in str(error)


# An HTTP-date Retry-After is understood too; a missing or garbage one gives None (the default is used later).
def test_http_429_with_date_or_missing_retry_after() -> None:
    later = format_datetime(datetime.now(timezone.utc) + timedelta(seconds=90), usegmt=True)
    dated = translate_error(http_error(429, {"Retry-After": later}))
    assert isinstance(dated, SwiggyRateLimitError) and 80 <= dated.retry_after_seconds <= 91
    bare = translate_error(http_error(429))
    assert isinstance(bare, SwiggyRateLimitError) and bare.retry_after_seconds is None
    assert parse_retry_after("soon") is None and parse_retry_after("") is None


# A 429 hidden inside the SDK's exception groups is still found.
def test_http_429_inside_exception_group() -> None:
    error = translate_error(BaseExceptionGroup("transport", [http_error(429, {"Retry-After": "5"})]))
    assert isinstance(error, SwiggyRateLimitError) and error.retry_after_seconds == 5


# Other HTTP failures stay "unavailable" (they may be retried; a rate limit may not).
def test_other_http_errors_are_not_rate_limits() -> None:
    assert isinstance(translate_error(http_error(503)), SwiggyUnavailableError)
    assert not isinstance(translate_error(http_error(503)), SwiggyRateLimitError)


# JSON-RPC -32000 (Swiggy's documented MCP form of 429) is a rate limit unless it says "method not allowed".
def test_json_rpc_32000_rate_limit() -> None:
    assert isinstance(translate_error(rpc_error(-32000, "Too many requests")), SwiggyRateLimitError)
    assert isinstance(translate_error(rpc_error(-32000, "Request failed")), SwiggyRateLimitError)  # unclear: safe side
    not_limit = translate_error(rpc_error(-32000, "Method not allowed"))
    assert isinstance(not_limit, SwiggyUnavailableError) and not isinstance(not_limit, SwiggyRateLimitError)
    assert isinstance(translate_error(rpc_error(-32603, "rate limit exceeded")), SwiggyRateLimitError)


# A tool answer whose error message talks about a rate limit is a rate limit, other refusals stay tool errors.
def test_tool_envelope_rate_limit_message() -> None:
    limited = SimpleNamespace(isError=True, content=[], structuredContent={
        "success": False, "error": {"message": "Rate limit exceeded, slow down"}})
    with pytest.raises(SwiggyRateLimitError):
        SwiggyMcpClient._read_result(limited)
    refused = SimpleNamespace(isError=True, content=[], structuredContent={
        "success": False, "error": {"message": "addressId is required"}})
    with pytest.raises(SwiggyToolError):
        SwiggyMcpClient._read_result(refused)


# ---------- Bounded cooldown ----------


# The wait is Swiggy's Retry-After when sent (else the default), always between the min and the max.
def test_cooldown_is_bounded() -> None:
    assert bounded_cooldown_seconds(None) == 120
    assert bounded_cooldown_seconds(60) == 60
    assert bounded_cooldown_seconds(0) == 15  # never hammer Swiggy, even if it says 0
    assert bounded_cooldown_seconds(999_999) == 1800  # a strange header cannot lock the app for days


# ---------- No retry, no reopening ----------


# A 429 on a REUSED session is not retried (unlike a stale session) and starts the cooldown.
def test_rate_limit_is_not_retried_and_starts_cooldown() -> None:
    async def scenario() -> None:
        manager, connection = manager_with(FakeSessionClient)
        await one_request(manager, connection.user_id)  # opens the session
        FakeSessionClient.instances[0].fail_calls = [SwiggyRateLimitError("429", retry_after_seconds=30)]
        with pytest.raises(SwiggyRateLimitError):
            await one_request(manager, connection.user_id)
        assert FakeSessionClient.instances[0].calls == ["search_menu", "search_menu"]  # tried once only
        assert len(FakeSessionClient.instances) == 1  # no second session was opened
        assert 25 < manager.cooldown_remaining(connection.user_id) <= 30

    asyncio.run(scenario())


# During the cooldown nothing reaches Swiggy: no tool call and no new session, for this student or others.
def test_cooldown_refuses_locally_for_everyone() -> None:
    async def scenario() -> None:
        manager, connection = manager_with(FakeSessionClient)
        await one_request(manager, connection.user_id)
        FakeSessionClient.instances[0].fail_calls = [SwiggyRateLimitError("429")]
        with pytest.raises(SwiggyRateLimitError):
            await one_request(manager, connection.user_id)
        calls_before = list(FakeSessionClient.instances[0].calls)

        with pytest.raises(SwiggyRateLimitError) as refused:
            await one_request(manager, connection.user_id)
        assert refused.value.retry_after_seconds and refused.value.retry_after_seconds > 100  # the 120 s default

        other = manager_with(FakeSessionClient)[1]
        manager._connections[other.user_id] = other  # a second student on the SAME manager
        with pytest.raises(SwiggyRateLimitError):  # aggregate limits are possible, so everyone waits
            await one_request(manager, other.user_id)
        assert FakeSessionClient.instances[0].calls == calls_before
        assert len(FakeSessionClient.instances) == 1  # no session opened for anyone

    asyncio.run(scenario())


# A rate-limited session whose transport broke is forgotten, but NOT reopened until the cooldown ends.
def test_broken_rate_limited_session_is_not_reopened(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_RATE_LIMIT_MIN_COOLDOWN_SECONDS", 1)

    holder: dict = {}

    # A fake client whose session breaks (as the SDK transport does after an HTTP 429) when it answers 429.
    class BreakingClient(FakeSessionClient):
        async def call_tool(self, name, arguments):
            if holder.get("break"):
                holder["break"] = False
                holder["connection"].mcp_session.request_close()
                raise SwiggyRateLimitError("429", retry_after_seconds=1)
            return await super().call_tool(name, arguments)

    async def scenario() -> None:
        manager, connection = manager_with(BreakingClient)
        holder["connection"] = connection
        await one_request(manager, connection.user_id)
        holder["break"] = True
        with pytest.raises(SwiggyRateLimitError):
            await one_request(manager, connection.user_id)
        assert connection.mcp_session is None  # the broken session was forgotten
        with pytest.raises(SwiggyRateLimitError):
            await one_request(manager, connection.user_id)
        assert len(FakeSessionClient.instances) == 1  # and no new session was opened during the cooldown
        await asyncio.sleep(1.1)
        assert await one_request(manager, connection.user_id) == {"tool": "search_menu"}  # works after the wait
        assert len(FakeSessionClient.instances) == 2

    asyncio.run(scenario())


# Disconnecting and reconnecting does not skip the cooldown (it is kept per user id, not per connection).
def test_reconnect_is_refused_during_cooldown() -> None:
    async def scenario() -> None:
        manager, connection = manager_with(FakeSessionClient)
        manager.note_rate_limit(connection.user_id, SwiggyRateLimitError("429", retry_after_seconds=60))
        await manager.disconnect(connection.user_id)
        with pytest.raises(SwiggyRateLimitError):
            await manager.connect(connection.user_id)

    asyncio.run(scenario())


# A second 429 can extend the cooldown but never shortens it.
def test_cooldown_never_shortened() -> None:
    async def scenario() -> None:
        manager, connection = manager_with(FakeSessionClient)
        manager.note_rate_limit(connection.user_id, SwiggyRateLimitError("429", retry_after_seconds=300))
        manager.note_rate_limit(connection.user_id, SwiggyRateLimitError("429", retry_after_seconds=20))
        assert manager.cooldown_remaining(connection.user_id) > 290

    asyncio.run(scenario())


# A rate limit during re-verification stores its own safe reason (the review stays pending).
def test_campus_find_reason_for_rate_limit() -> None:
    assert _reason_for_provider_error(SwiggyRateLimitError("429")) == "PROVIDER_RATE_LIMITED"


# ---------- Through the API ----------


# A Swiggy 429 gives the student a 429 with a reason code and Retry-After; the status shows the cooldown;
# the next search and a reconnect are refused without calling Swiggy.
def test_api_rate_limit_answer_status_and_reconnect(live_client, campus) -> None:  # noqa: F811
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    FakeMcp.call_error = SwiggyRateLimitError("Swiggy is limiting requests (HTTP 429)", retry_after_seconds=90)

    response = live_client.get(SEARCH_URL, params=SEARCH_PARAMS, headers=headers)
    assert response.status_code == 429
    detail = response.json()["detail"]
    assert detail["code"] == "SWIGGY_RATE_LIMITED" and 85 <= detail["retry_after_seconds"] <= 90
    assert "resets" in detail["message"]  # no reset time is promised
    assert 85 <= int(response.headers["retry-after"]) <= 90

    FakeMcp.call_error = None
    calls_before = len(FakeMcp.calls)
    again = live_client.get(SEARCH_URL, params=SEARCH_PARAMS, headers=headers)
    assert again.status_code == 429 and len(FakeMcp.calls) == calls_before  # refused locally

    status = live_client.get("/api/v1/swiggy/status", headers=headers).json()
    assert status["connected"] is True and 80 <= status["cooldown_seconds"] <= 90

    live_client.delete("/api/v1/swiggy/connection", headers=headers)
    reconnect = live_client.post("/api/v1/swiggy/connect", headers=headers)
    assert reconnect.status_code == 429 and reconnect.json()["detail"]["code"] == "SWIGGY_RATE_LIMITED"


# Order history uses the same 429 answer.
def test_api_orders_rate_limited(live_client, campus) -> None:  # noqa: F811
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    connection_manager.note_rate_limit(uuid.UUID(user_id), SwiggyRateLimitError("429", retry_after_seconds=40))
    response = live_client.get("/api/v1/swiggy/orders", headers=headers)
    assert response.status_code == 429 and response.json()["detail"]["code"] == "SWIGGY_RATE_LIMITED"


# Without any rate limit the status has no cooldown.
def test_api_status_without_cooldown(live_client, campus) -> None:  # noqa: F811
    headers, _ = make_user(live_client, campus)
    assert live_client.get("/api/v1/swiggy/status", headers=headers).json()["cooldown_seconds"] is None
