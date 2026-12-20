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

import httpx

from app.core.config import settings
from app.exceptions.swiggy_exceptions import (
    SwiggyConnectionBusyError,
    SwiggyConnectionRequiredError,
    SwiggyError,
    SwiggyTimeoutError,
)
from app.integrations.swiggy.client import SwiggyMcpClient
from app.integrations.swiggy.order_refs import order_reference_store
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


# Asks Swiggy to end the session for this access token (Swiggy's documented POST /auth/logout).
# Returns True when Swiggy accepted it. The token is only sent to Swiggy and never logged.
async def revoke_at_swiggy(access_token: str) -> bool:
    try:
        async with httpx.AsyncClient(timeout=10) as http:
            response = await http.post(SWIGGY_LOGOUT_URL, headers={"Authorization": f"Bearer {access_token}"})
        return response.is_success
    except httpx.HTTPError:
        return False


# Owns all students' Swiggy connections (see the warning at the top of this file).
class SwiggyConnectionManager:
    # Starts with no connections and no pending login.
    def __init__(self) -> None:
        self._connections: dict[uuid.UUID, UserConnection] = {}
        self._pending_user: uuid.UUID | None = None

    # Creates an MCP client that uses a student's own OAuth provider (the one place clients are built).
    def build_client(self, provider: SwiggyOAuthProvider, timeout_seconds: float) -> SwiggyMcpClient:
        return SwiggyMcpClient(settings.SWIGGY_MCP_URL, timeout_seconds, auth=provider)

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
    def mark_expired(self, user_id: uuid.UUID) -> None:
        connection = self._connections.get(user_id)
        if connection is not None and connection.status == ConnectionStatus.CONNECTED:
            connection.status = ConnectionStatus.EXPIRED
            connection.session.storage.clear()
            connection.session.allow_interactive = False
            order_reference_store.clear_user(user_id)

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

    # Gives exclusive use of one student's OAuth provider; raises if they are not connected.
    @asynccontextmanager
    async def use_provider(self, user_id: uuid.UUID) -> AsyncIterator[SwiggyOAuthProvider]:
        connection = self._connections.get(user_id)
        self._refresh_expiry(connection)
        if connection is None or connection.status != ConnectionStatus.CONNECTED:
            raise SwiggyConnectionRequiredError("Swiggy account is not connected")
        async with connection.lock:
            self._refresh_expiry(connection)
            if connection.status != ConnectionStatus.CONNECTED:
                raise SwiggyConnectionRequiredError("Swiggy connection expired")
            yield connection.provider

    # Cancels a pending login, stops the listener and wipes this connection's credentials.
    async def _discard(self, connection: UserConnection) -> None:
        if connection.task is not None and not connection.task.done():
            connection.task.cancel()
            with suppress(asyncio.CancelledError, Exception):
                await connection.task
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
        order_reference_store.clear_all()


# The single in-memory manager used by the app (single worker, local development).
connection_manager = SwiggyConnectionManager()
