"""Keeps one Swiggy login per NSUT Bites user, in memory only.

LOCAL DEVELOPMENT ONLY. Connections live in this process's memory:
  * restarting the backend (or stopping it) forgets every connection, so users must reconnect;
  * it only works with ONE worker process (workers would not share this memory);
  * there is ONE fixed local callback port, so only one login can be pending at a time.
Tokens are never stored in the database, .env, logs or API responses.
"""

import asyncio
import time
import uuid
from contextlib import asynccontextmanager, suppress
from dataclasses import dataclass, field
from enum import Enum
from collections.abc import AsyncIterator
from typing import Any

import httpx

from app.core.config import settings
from app.exceptions.swiggy_exceptions import (
    SwiggyConnectionBusyError,
    SwiggyConnectionRequiredError,
    SwiggyError,
    SwiggyInvalidResponseError,
    SwiggyRateLimitError,
    SwiggyTimeoutError,
    SwiggyToolError,
    SwiggyToolNotAllowedError,
    SwiggyUnavailableError,
)
from app.integrations.swiggy import timing
from app.integrations.swiggy.client import SwiggyMcpClient
from app.integrations.swiggy.order_refs import order_reference_store
from app.integrations.swiggy.persistent_session import PersistentMcpSession
from app.integrations.swiggy.oauth import (
    DEFAULT_ATTEMPT_TTL_SECONDS,
    LocalAuthorizationSession,
    SwiggyOAuthProvider,
)

# How long connect() waits for Swiggy to give us the login URL (discovery + registration).
URL_WAIT_SECONDS = 20.0
SWIGGY_LOGOUT_URL = "https://mcp.swiggy.com/auth/logout"


# The five states of a student's Swiggy connection.
class ConnectionStatus(str, Enum):
    DISCONNECTED = "disconnected"
    PENDING = "pending"
    CONNECTED = "connected"
    FAILED = "failed"
    EXPIRED = "expired"


# Everything we hold for one student: their own session, OAuth provider, state and lock.
@dataclass
class UserConnection:
    user_id: uuid.UUID
    session: LocalAuthorizationSession
    provider: SwiggyOAuthProvider
    # A new id for every connection, so order references from an older connection stop working.
    connection_id: uuid.UUID = field(default_factory=uuid.uuid4)
    status: ConnectionStatus = ConnectionStatus.PENDING
    authorization_url: str | None = None
    started_at: float = field(default_factory=time.monotonic)
    expires_at: float | None = None
    error: str | None = None
    task: asyncio.Task[None] | None = None
    url_ready: asyncio.Future[str] = field(default_factory=lambda: asyncio.get_running_loop().create_future())
    # Only one MCP call at a time per student, so token refresh can never race.
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    # This student's reused MCP session (Task 09A), or None. It belongs to THIS connection only.
    mcp_session: PersistentMcpSession | None = None
    # ONLY the chosen Swiggy address id (never address text or phone numbers) and when it was read.
    address_id: str | None = None
    address_saved_at: float = 0.0

    # Returns the cached address id while it is fresh enough, otherwise None.
    def cached_address_id(self) -> str | None:
        max_age = settings.SWIGGY_ADDRESS_CACHE_SECONDS
        if self.address_id is None or max_age <= 0 or time.monotonic() - self.address_saved_at > max_age:
            return None
        return self.address_id

    # Keeps only the address id for a short while (when the cache is switched on).
    def remember_address_id(self, address_id: str) -> None:
        if settings.SWIGGY_ADDRESS_CACHE_SECONDS > 0:
            self.address_id, self.address_saved_at = address_id, time.monotonic()

    # Forgets the cached address id (disconnect, expiry, or Swiggy rejected it).
    def forget_address_id(self) -> None:
        self.address_id, self.address_saved_at = None, 0.0


# What one food request gets while it holds the student's lock: tool calls through the student's MCP
# session, plus that student's short-lived cached address id. It is never shared between students.
class ConnectionClient:
    # Wraps either the shared session of this connection (manager given) or a one-request client.
    def __init__(
        self,
        connection: UserConnection,
        manager: "SwiggyConnectionManager | None" = None,
        one_request_client: SwiggyMcpClient | None = None,
    ) -> None:
        self._connection = connection
        self._manager = manager
        self._one_request_client = one_request_client

    # Calls one allowed read-only tool (the client underneath still checks the allow-list first).
    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if self._one_request_client is not None:
            return await self._one_request_client.call_tool(tool_name, arguments)
        assert self._manager is not None
        return await self._manager.call_shared(self._connection, tool_name, arguments)

    # Returns this student's cached address id when it is still fresh, otherwise None.
    def cached_address_id(self) -> str | None:
        return self._connection.cached_address_id()

    # Remembers only the chosen address id for this student.
    def remember_address_id(self, address_id: str) -> None:
        self._connection.remember_address_id(address_id)

    # Forgets this student's cached address id.
    def forget_address_id(self) -> None:
        self._connection.forget_address_id()


# Asks Swiggy to end the session for this access token (Swiggy's documented POST /auth/logout).
# Returns True when Swiggy accepted it. The token is only sent to Swiggy and never logged.
async def revoke_at_swiggy(access_token: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=10) as http:
            response = await http.post(SWIGGY_LOGOUT_URL, headers={"Authorization": f"Bearer {access_token}"})
        return response.is_success
    except httpx.HTTPError:
        return False


# Turns Swiggy's optional Retry-After into the wait NSUT Bites will actually use: the default when Swiggy
# gave none, always kept between the configured minimum and maximum (a bounded cooldown).
def bounded_cooldown_seconds(retry_after_seconds: float | None) -> float:
    wanted = settings.SWIGGY_RATE_LIMIT_DEFAULT_COOLDOWN_SECONDS if retry_after_seconds is None else retry_after_seconds
    low = settings.SWIGGY_RATE_LIMIT_MIN_COOLDOWN_SECONDS
    high = max(low, settings.SWIGGY_RATE_LIMIT_MAX_COOLDOWN_SECONDS)
    return float(min(max(wanted, low), high))


# Owns all students' Swiggy connections (see the warning at the top of this file).
class SwiggyConnectionManager:
    # Starts with no connections, no pending login and no rate-limit cooldowns.
    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, UserConnection] = {}
        self._pending_user: uuid.UUID | None = None
        # Rate-limit cooldowns (monotonic deadlines). Kept per user id, not per connection, so that
        # disconnecting and reconnecting cannot skip a cooldown. The aggregate one covers every student,
        # because Swiggy has per-user AND aggregate caps and a 429 does not say which one was hit.
        self._user_cooldown_until: dict[uuid.UUID, float] = {}
        self._aggregate_cooldown_until: float = 0.0

    # Seconds this student must still wait before NSUT Bites may call Swiggy again (0 = no cooldown).
    def cooldown_remaining(self, user_id: uuid.UUID) -> float:
        now = time.monotonic()
        deadline = max(self._user_cooldown_until.get(user_id, 0.0), self._aggregate_cooldown_until)
        if deadline <= now:
            self._user_cooldown_until.pop(user_id, None)
            return 0.0
        return deadline - now

    # Refuses at once (without contacting Swiggy) while a rate-limit cooldown is running.
    def _raise_if_cooling_down(self, user_id: uuid.UUID) -> None:
        remaining = self.cooldown_remaining(user_id)
        if remaining > 0:
            raise SwiggyRateLimitError("Swiggy rate-limit cooldown is still running", retry_after_seconds=remaining)

    # Starts (or extends, never shortens) the cooldown after Swiggy rate-limited a request of this student.
    # Conservative on purpose: the same wait is applied to this student AND to all students.
    # The error is updated to carry the wait actually applied, so the API reports exactly that.
    def note_rate_limit(self, user_id: uuid.UUID, error: SwiggyRateLimitError) -> float:
        wait = bounded_cooldown_seconds(error.retry_after_seconds)
        deadline = time.monotonic() + wait
        self._user_cooldown_until[user_id] = max(self._user_cooldown_until.get(user_id, 0.0), deadline)
        self._aggregate_cooldown_until = max(self._aggregate_cooldown_until, deadline)
        error.retry_after_seconds = self.cooldown_remaining(user_id)
        timing.note("rate_limit_cooldown_started")
        return wait

    # Creates an MCP client that uses a student's own OAuth provider (the one place clients are built).
    def build_client(self, provider: SwiggyOAuthProvider, timeout_seconds: float) -> SwiggyMcpClient:
        return SwiggyMcpClient(settings.SWIGGY_MCP_URL, timeout_seconds, auth=provider)

    # Creates the client for a reused session: same student provider, but a failed call never closes it
    # (only the session's owner task may close it).
    def _build_shared_client(self, provider: SwiggyOAuthProvider) -> SwiggyMcpClient:
        client = self.build_client(provider, settings.SWIGGY_MCP_TIMEOUT_SECONDS)
        client.close_on_failure = False
        return client

    # Returns this connection's open shared session, opening a new one when there is none or it broke.
    # The caller holds the student's lock. Also says whether an existing session was reused.
    async def _shared_session(self, connection: UserConnection) -> tuple[PersistentMcpSession, bool]:
        session = connection.mcp_session
        if session is not None and session.is_usable:
            timing.note("session_reused")
            return session, True
        await self._close_session(connection)
        session = PersistentMcpSession(
            lambda: self._build_shared_client(connection.provider), settings.SWIGGY_MCP_SESSION_IDLE_SECONDS
        )
        try:
            await session.open()  # raises the real reason (for example an expired login) if opening fails
        except BaseException:
            session.request_close()  # e.g. the request was cancelled mid-open: never leave an orphan session
            raise
        connection.mcp_session = session
        return session, False

    # Calls one tool through the student's shared session. A reused session that turns out to be stale
    # (closed or protocol error) is replaced and the read-only call is tried ONCE more on a fresh session.
    # Swiggy's own refusals and unreadable answers are passed on (the session itself is still fine).
    # A rate limit is never retried and never causes a new session to be opened.
    async def call_shared(self, connection: UserConnection, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        for attempt in (1, 2):
            session, reused = await self._shared_session(connection)
            try:
                return await session.call_tool(tool_name, arguments)
            except SwiggyRateLimitError:
                # Never retried and never reopened here. A session that still works is kept for after the
                # cooldown; a broken one is only forgotten (its owner task is already closing it).
                if not session.is_usable:
                    await self._close_session(connection)
                raise
            except (SwiggyToolError, SwiggyInvalidResponseError, SwiggyToolNotAllowedError):
                raise
            except asyncio.CancelledError:
                raise  # the request was cancelled; the session stays usable for the next request
            except SwiggyUnavailableError:
                await self._close_session(connection)  # waits until the owner task has finished closing
                real_cause = session.failure
                if isinstance(real_cause, SwiggyError) and not isinstance(real_cause, SwiggyUnavailableError):
                    raise real_cause from None  # e.g. the login expired or a 429: report that, do not retry
                if reused and attempt == 1:
                    timing.note("stale_session_retried")
                    continue
                raise
            except BaseException:
                await self._close_session(connection)  # timeouts and auth problems: never reuse that session
                raise
        raise SwiggyUnavailableError("Swiggy session could not be reopened")  # not reached

    # Closes this connection's shared session (its owner task does the closing) and forgets it.
    async def _close_session(self, connection: UserConnection) -> None:
        session, connection.mcp_session = connection.mcp_session, None
        if session is not None:
            await session.close()

    # Gives one food request the student's MCP access while holding their lock. With
    # SWIGGY_REUSE_MCP_SESSIONS the shared session is used; otherwise a new client is opened and
    # closed for this request only (the original behaviour).
    # A rate limit anywhere inside starts the cooldown, so the following requests are refused locally.
    @asynccontextmanager
    async def use_client(self, user_id: uuid.UUID) -> AsyncIterator[ConnectionClient]:
        try:
            async with self.use_provider(user_id) as provider:
                connection = self._connections[user_id]
                if settings.SWIGGY_REUSE_MCP_SESSIONS:
                    yield ConnectionClient(connection, manager=self)
                    return
                client = self.build_client(provider, settings.SWIGGY_MCP_TIMEOUT_SECONDS)
                async with client:
                    yield ConnectionClient(connection, one_request_client=client)
        except SwiggyRateLimitError as error:
            if self.cooldown_remaining(user_id) <= 0:  # a fresh 429 from Swiggy (not our own refusal)
                self.note_rate_limit(user_id, error)
            raise

    # Moves a connected student to "expired" when their local session lifetime is over.
    def _refresh_expiry(self, connection: UserConnection | None) -> None:
        if (
            connection is not None
            and connection.status == ConnectionStatus.CONNECTED
            and connection.expires_at is not None
            and time.monotonic() > connection.expires_at
        ):
            self.mark_expired(connection.user_id)

    # Marks a connection expired and wipes its tokens, so the student must connect again.
    # Its shared MCP session is told to close (by its owner task) and the cached address id is forgotten.
    def mark_expired(self, user_id: uuid.UUID) -> None:
        connection = self._connections.get(user_id)
        if connection is not None and connection.status == ConnectionStatus.CONNECTED:
            connection.status = ConnectionStatus.EXPIRED
            connection.session.storage.clear()
            connection.session.allow_interactive = False
            order_reference_store.clear_user(user_id)
            connection.forget_address_id()
            if connection.mcp_session is not None:
                connection.mcp_session.request_close()
                connection.mcp_session = None

    # Returns the id of this student's CURRENT connected session, or None if they are not connected.
    def get_connection_id(self, user_id: uuid.UUID) -> uuid.UUID | None:
        connection = self._connections.get(user_id)
        self._refresh_expiry(connection)
        if connection is not None and connection.status == ConnectionStatus.CONNECTED:
            return connection.connection_id
        return None

    # Returns the status of one student's connection (a student with none is "disconnected").
    def get_status(self, user_id: uuid.UUID) -> tuple[ConnectionStatus, str | None]:
        connection = self._connections.get(user_id)
        self._refresh_expiry(connection)
        if connection is None:
            return ConnectionStatus.DISCONNECTED, None
        return connection.status, connection.error

    # Runs in the background: performs the SDK login, waits for the browser, then stores the result.
    async def _run_authorization(self, connection: UserConnection) -> None:
        try:
            client = self.build_client(connection.provider, DEFAULT_ATTEMPT_TTL_SECONDS + 30)
            async with client:
                await client.list_tools()  # proves the new login really works
            connection.status = ConnectionStatus.CONNECTED
            connection.expires_at = time.monotonic() + settings.SWIGGY_SESSION_LIFETIME_MINUTES * 60
            connection.session.allow_interactive = False
        except asyncio.CancelledError:
            connection.status = ConnectionStatus.DISCONNECTED
            raise
        except SwiggyRateLimitError as error:  # Swiggy rate-limited the login itself: pause before any new attempt
            self.note_rate_limit(connection.user_id, error)
            connection.status = ConnectionStatus.FAILED
            connection.error = "Swiggy is limiting requests right now. Wait for the cooldown, then connect again."
            connection.session.storage.clear()
            if not connection.url_ready.done():
                connection.url_ready.set_exception(error)
        except Exception as error:  # SwiggyError or anything unexpected: never leak details
            connection.status = ConnectionStatus.FAILED
            connection.error = str(error)[:300] if isinstance(error, SwiggyError) else "Unexpected error during Swiggy login"
            connection.session.storage.clear()
            if not connection.url_ready.done():
                connection.url_ready.set_exception(error)
        finally:
            await connection.session.stop_listener()  # tokens stay; only the callback listener closes
            if self._pending_user == connection.user_id:
                self._pending_user = None

    # Starts a Swiggy login for this student and returns their connection (with the login URL when pending).
    async def connect(self, user_id: uuid.UUID) -> UserConnection:
        existing = self._connections.get(user_id)
        self._refresh_expiry(existing)
        if existing is not None and existing.status in (ConnectionStatus.CONNECTED, ConnectionStatus.PENDING):
            return existing
        self._raise_if_cooling_down(user_id)  # no new Swiggy login while Swiggy is rate-limiting us
        if self._pending_user is not None:
            raise SwiggyConnectionBusyError("Another Swiggy authorization is in progress")

        if existing is not None:
            await self._discard(existing)  # old failed/expired connection
        session = LocalAuthorizationSession(
            port=settings.SWIGGY_OAUTH_CALLBACK_PORT,
            show_url=lambda url: self._on_url(user_id, url),
        )
        connection = UserConnection(user_id=user_id, session=session, provider=session.build_provider(settings.SWIGGY_MCP_URL))
        self._connections[user_id] = connection
        self._pending_user = user_id  # set before any await, so two requests cannot both start
        connection.task = asyncio.create_task(self._run_authorization(connection))
        try:
            connection.authorization_url = await asyncio.wait_for(asyncio.shield(connection.url_ready), URL_WAIT_SECONDS)
        except asyncio.TimeoutError:
            await self._discard(connection)
            raise SwiggyTimeoutError("Swiggy did not give a login link in time") from None
        except BaseException:
            await self._discard(connection)
            raise
        return connection

    # Receives the Swiggy login URL from the OAuth session and hands it to connect().
    def _on_url(self, user_id: uuid.UUID, url: str) -> None:
        connection = self._connections.get(user_id)
        if connection is not None and not connection.url_ready.done():
            connection.url_ready.set_result(url)

    # Seconds left before a pending login attempt runs out.
    def seconds_left(self, connection: UserConnection) -> int:
        return max(0, int(DEFAULT_ATTEMPT_TTL_SECONDS - (time.monotonic() - connection.started_at)))

    # Gives exclusive use of one student's OAuth provider; raises if they are not connected or a
    # rate-limit cooldown is running. The time spent waiting for the student's lock is recorded as "lock_wait".
    @asynccontextmanager
    async def use_provider(self, user_id: uuid.UUID) -> AsyncIterator[SwiggyOAuthProvider]:
        connection = self._connections.get(user_id)
        self._refresh_expiry(connection)
        if connection is None or connection.status != ConnectionStatus.CONNECTED:
            raise SwiggyConnectionRequiredError("Swiggy account is not connected")
        self._raise_if_cooling_down(user_id)  # refused locally: Swiggy is not contacted during a cooldown
        waiting_since = time.perf_counter()
        async with connection.lock:
            timing.record("lock_wait", waiting_since)
            self._refresh_expiry(connection)
            if connection.status != ConnectionStatus.CONNECTED:
                raise SwiggyConnectionRequiredError("Swiggy connection expired")
            self._raise_if_cooling_down(user_id)  # a request we waited behind may have been rate-limited
            yield connection.provider

    # Cancels a pending login, closes the shared MCP session, stops the listener and wipes this
    # connection's credentials and cached address id.
    async def _discard(self, connection: UserConnection) -> None:
        if connection.task is not None and not connection.task.done():
            connection.task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await connection.task
        await self._close_session(connection)  # before the tokens are wiped: its owner task closes it cleanly
        connection.forget_address_id()
        await connection.session.close()
        order_reference_store.clear_user(connection.user_id)
        if self._pending_user == connection.user_id:
            self._pending_user = None
        if self._connections.get(connection.user_id) is connection:
            del self._connections[connection.user_id]

    # Disconnects one student locally. Optionally also ends their Swiggy session. Returns True if revoked.
    async def disconnect(self, user_id: uuid.UUID, revoke_provider_session: bool = False) -> bool:
        connection = self._connections.get(user_id)
        if connection is None:
            return False
        revoked = False
        if revoke_provider_session:
            tokens = await connection.session.storage.get_tokens()
            if tokens is not None:
                revoked = await revoke_at_swiggy(tokens.access_token)
        await self._discard(connection)
        return revoked

    # Application shutdown: cancels pending logins, closes listeners and wipes everything.
    async def shutdown(self) -> None:
        for connection in list(self._connections.values()):
            await self._discard(connection)
        self._connections.clear()
        self._pending_user = None
        self._user_cooldown_until.clear()
        self._aggregate_cooldown_until = 0.0
        order_reference_store.clear_all()


# The single in-memory manager used by the app (single worker, local development).
connection_manager = SwiggyConnectionManager()
