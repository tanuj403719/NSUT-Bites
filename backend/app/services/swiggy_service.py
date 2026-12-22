import math
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from app.core.config import settings
from app.exceptions.swiggy_exceptions import (
    SwiggyAuthorizationError,
    SwiggyAuthRequiredError,
    SwiggyConnectionRequiredError,
    SwiggyConnectNotAllowedError,
)
from app.integrations.swiggy.connection_manager import (
    ConnectionClient,
    ConnectionStatus,
    SwiggyConnectionManager,
    connection_manager,
)
from app.integrations.swiggy.oauth import SwiggyOAuthProvider
from app.schemas.swiggy_schema import (
    SwiggyConnectResponse,
    SwiggyDisconnectResponse,
    SwiggyStatusResponse,
)

# Plain-English message for each connection state.
STATUS_MESSAGES = {
    ConnectionStatus.DISCONNECTED: "Swiggy is not connected. Call POST /api/v1/swiggy/connect.",
    ConnectionStatus.PENDING: "Waiting for you to finish the login on Swiggy's page.",
    ConnectionStatus.CONNECTED: "Swiggy is connected.",
    ConnectionStatus.FAILED: "The Swiggy login failed. Connect again.",
    ConnectionStatus.EXPIRED: "The Swiggy connection expired. Connect again.",
}


# Business logic for connecting a student's Swiggy account (separate from NSUT Bites login).
class SwiggyService:
    # Uses the shared in-memory manager unless a different one is given (tests).
    def __init__(self, manager: SwiggyConnectionManager = connection_manager) -> None:
        self._manager = manager

    # Starts the Swiggy login for this student and returns the official login URL.
    async def connect_account(self, user_id: uuid.UUID) -> SwiggyConnectResponse:
        if settings.ENVIRONMENT != "development":
            raise SwiggyConnectNotAllowedError("Swiggy connections are only allowed in local development")
        connection = await self._manager.connect(user_id)
        if connection.status == ConnectionStatus.PENDING:
            return SwiggyConnectResponse(
                status="pending",
                authorization_url=connection.authorization_url,
                expires_in=self._manager.seconds_left(connection),
            )
        return SwiggyConnectResponse(status=connection.status.value)

    # Returns this student's connection state (nobody else's), plus any rate-limit cooldown still running.
    def get_connection_status(self, user_id: uuid.UUID) -> SwiggyStatusResponse:
        status, error = self._manager.get_status(user_id)
        message = STATUS_MESSAGES[status]
        if status == ConnectionStatus.FAILED and error:
            message = f"{message} Reason: {error}"
        remaining = self._manager.cooldown_remaining(user_id)
        return SwiggyStatusResponse(
            status=status.value,
            connected=status == ConnectionStatus.CONNECTED,
            message=message,
            cooldown_seconds=math.ceil(remaining) if remaining > 0 else None,
        )

    # Disconnects this student. By default only local data is cleared; Swiggy's own session is kept.
    async def disconnect_account(
        self, user_id: uuid.UUID, revoke_provider_session: bool = False
    ) -> SwiggyDisconnectResponse:
        revoked = await self._manager.disconnect(user_id, revoke_provider_session)
        if revoked:
            message = "Disconnected locally and your Swiggy session was ended at Swiggy."
        elif revoke_provider_session:
            message = "Disconnected locally. Swiggy could not confirm ending your Swiggy session."
        else:
            message = (
                "Disconnected locally: this app forgot your Swiggy login. Your session at Swiggy "
                "was not ended. Use revoke_at_swiggy=true to also end it."
            )
        return SwiggyDisconnectResponse(status="disconnected", message=message, provider_session_revoked=revoked)

    # Gives this student's own OAuth provider (locked, so refreshes cannot race); raises if not connected.
    @asynccontextmanager
    async def get_authorized_provider(self, user_id: uuid.UUID) -> AsyncIterator[SwiggyOAuthProvider]:
        async with self._manager.use_provider(user_id) as provider:
            yield provider

    # Gives this student's food queries their MCP access (their reused session, or a one-request client
    # when SWIGGY_REUSE_MCP_SESSIONS is off), together with their short-lived cached address id.
    # It never starts a browser login: if Swiggy rejects the saved login, the connection is marked
    # expired (which also closes the reused session) and the student must reconnect.
    @asynccontextmanager
    async def authorized_client(self, user_id: uuid.UUID) -> AsyncIterator[ConnectionClient]:
        try:
            async with self._manager.use_client(user_id) as client:
                yield client
        except (SwiggyAuthorizationError, SwiggyAuthRequiredError):
            self._manager.mark_expired(user_id)
            raise SwiggyConnectionRequiredError("Swiggy connection expired") from None
