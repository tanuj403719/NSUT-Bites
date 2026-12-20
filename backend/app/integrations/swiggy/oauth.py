"""Local developer login to Swiggy MCP (OAuth authorization code flow + PKCE S256).

The MCP SDK's OAuthClientProvider does discovery, dynamic client registration, PKCE and the
code exchange. This file only adds what the SDK leaves to us:
  * a tiny local web server that receives Swiggy's redirect (the "callback"),
  * a single-use, expiring record of each login attempt (state check, replay protection),
  * an in-memory token store that belongs to ONE login session only.
Tokens are never written to disk, the database, .env or the terminal.
"""

import asyncio
import secrets
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any
from urllib.parse import parse_qs, urlsplit

import httpx
from mcp.client.auth import OAuthClientProvider, TokenStorage
from mcp.shared.auth import OAuthClientInformationFull, OAuthClientMetadata, OAuthToken
from pydantic import AnyUrl

from app.exceptions.swiggy_exceptions import SwiggyAuthorizationError

DEFAULT_CALLBACK_PORT = 8765
DEFAULT_ATTEMPT_TTL_SECONDS = 300.0
SWIGGY_SCOPE = "mcp:tools"  # the scope shown in Swiggy's authorize example


# Keeps tokens and the registered client info in memory only, for one login session.
class InMemoryTokenStorage(TokenStorage):
    # Starts empty.
    def __init__(self) -> None:
        self._tokens: OAuthToken | None = None
        self._client_info: OAuthClientInformationFull | None = None

    # Returns the stored tokens (or None).
    async def get_tokens(self) -> OAuthToken | None:
        return self._tokens

    # Remembers the tokens in memory.
    async def set_tokens(self, tokens: OAuthToken) -> None:
        self._tokens = tokens

    # Returns the client registration info (or None).
    async def get_client_info(self) -> OAuthClientInformationFull | None:
        return self._client_info

    # Remembers the client registration info in memory.
    async def set_client_info(self, client_info: OAuthClientInformationFull) -> None:
        self._client_info = client_info

    # Forgets everything.
    def clear(self) -> None:
        self._tokens = None
        self._client_info = None

    # True while any token is still held (used by tests to prove cleanup).
    @property
    def holds_tokens(self) -> bool:
        return self._tokens is not None


# One login attempt: the "state" we expect back, when it started, and whether it was already used.
@dataclass
class AuthorizationAttempt:
    expected_state: str
    ttl_seconds: float = DEFAULT_ATTEMPT_TTL_SECONDS
    started_at: float = field(default_factory=time.monotonic)
    used: bool = False

    # Checks a returned state. Wrong state, expired attempt, or reuse raises; success marks it used.
    def validate_and_consume(self, returned_state: str | None, now: float | None = None) -> None:
        current_time = time.monotonic() if now is None else now
        if self.used:
            raise SwiggyAuthorizationError("This authorization attempt was already used")
        if current_time - self.started_at > self.ttl_seconds:
            raise SwiggyAuthorizationError("This authorization attempt has expired")
        if returned_state is None or not secrets.compare_digest(returned_state, self.expected_state):
            raise SwiggyAuthorizationError("Authorization state did not match")
        self.used = True


# The SDK builds the token request as form data, but Swiggy's docs say the token endpoint takes JSON.
# This subclass re-sends exactly the same fields as a JSON body. Nothing else is changed.
class SwiggyOAuthProvider(OAuthClientProvider):
    # Converts a form-encoded request built by the SDK into a JSON request.
    @staticmethod
    def _as_json_request(request: httpx.Request) -> httpx.Request:
        fields = {key: values[-1] for key, values in parse_qs(request.content.decode()).items()}
        headers = {k: v for k, v in request.headers.items() if k.lower() not in ("content-type", "content-length")}
        headers["Content-Type"] = "application/json"
        return httpx.Request(request.method, request.url, json=fields, headers=headers)

    # Builds the code-exchange request, sent as JSON.
    async def _exchange_token_authorization_code(self, *args: Any, **kwargs: Any) -> httpx.Request:
        return self._as_json_request(await super()._exchange_token_authorization_code(*args, **kwargs))

    # Builds the token-refresh request, sent as JSON.
    async def _refresh_token(self) -> httpx.Request:
        return self._as_json_request(await super()._refresh_token())


# A short, friendly page shown in the browser after Swiggy redirects back.
def _html_page(message: str) -> bytes:
    body = f"<html><body style='font-family:sans-serif'><h3>{message}</h3><p>You can close this tab.</p></body></html>"
    return body.encode()


# One local login session: callback server + attempt record + this session's own token storage.
class LocalAuthorizationSession:
    # Chooses the callback port, attempt lifetime and how to show the Swiggy URL to the developer.
    def __init__(
        self,
        port: int = DEFAULT_CALLBACK_PORT,
        ttl_seconds: float = DEFAULT_ATTEMPT_TTL_SECONDS,
        show_url: Callable[[str], None] = print,
    ) -> None:
        self.port = port
        self.ttl_seconds = ttl_seconds
        self._show_url = show_url
        self.storage = InMemoryTokenStorage()
        self.attempt: AuthorizationAttempt | None = None
        self._server: asyncio.AbstractServer | None = None
        self._result: asyncio.Future[tuple[str, str]] | None = None
        # Only an explicit "connect" may open a browser login. After that this is switched off,
        # so an expired token during a normal request fails instead of starting a new login.
        self.allow_interactive = True

    # The exact callback address. This is the only redirect URI we register and use.
    @property
    def redirect_uri(self) -> str:
        return f"http://localhost:{self.port}/callback"

    # Creates the SDK OAuth provider wired to this session (dynamic registration, PKCE S256, scope mcp:tools).
    def build_provider(self, server_url: str) -> SwiggyOAuthProvider:
        metadata = OAuthClientMetadata(
            redirect_uris=[AnyUrl(self.redirect_uri)],
            token_endpoint_auth_method="none",
            grant_types=["authorization_code", "refresh_token"],
            response_types=["code"],
            scope=SWIGGY_SCOPE,
            client_name="Local Dev MCP Client",  # generic on purpose
        )
        return SwiggyOAuthProvider(
            server_url=server_url,
            client_metadata=metadata,
            storage=self.storage,
            redirect_handler=self.redirect_handler,
            callback_handler=self.callback_handler,
            timeout=self.ttl_seconds,
        )

    # Called by the SDK with the official Swiggy authorization URL: remember the state, start listening, show the URL.
    async def redirect_handler(self, authorization_url: str) -> None:
        if not self.allow_interactive:
            raise SwiggyAuthorizationError("Swiggy authorization expired; connect again")
        state = parse_qs(urlsplit(authorization_url).query).get("state", [None])[0]
        if not state:
            raise SwiggyAuthorizationError("Authorization URL had no state")
        self.attempt = AuthorizationAttempt(expected_state=state, ttl_seconds=self.ttl_seconds)
        self._result = asyncio.get_running_loop().create_future()
        try:
            # "localhost" means this computer only (loopback); nothing outside can reach it.
            self._server = await asyncio.start_server(self._handle_connection, "localhost", self.port)
        except OSError:
            raise SwiggyAuthorizationError("The local callback port is already in use") from None
        self._show_url(authorization_url)

    # Called by the SDK: waits until the browser comes back to our callback, then returns (code, state).
    async def callback_handler(self) -> tuple[str, str | None]:
        if self._result is None:
            raise SwiggyAuthorizationError("Authorization was not started")
        try:
            return await asyncio.wait_for(asyncio.shield(self._result), timeout=self.ttl_seconds)
        except asyncio.TimeoutError:
            raise SwiggyAuthorizationError("Timed out waiting for the Swiggy authorization") from None

    # Checks the callback query (error / state / code). Returns the code, or raises SwiggyAuthorizationError.
    def process_callback(self, query: dict[str, list[str]]) -> tuple[str, str]:
        if self.attempt is None:
            raise SwiggyAuthorizationError("No authorization attempt is in progress")
        if "error" in query:
            error_code = query["error"][0][:40]  # e.g. access_denied; short and not secret
            raise SwiggyAuthorizationError(f"Swiggy returned an authorization error: {error_code}")
        returned_state = query.get("state", [None])[0]
        code = query.get("code", [None])[0]
        self.attempt.validate_and_consume(returned_state)
        if not code:
            raise SwiggyAuthorizationError("Callback had no authorization code")
        return code, returned_state  # type: ignore[return-value]

    # Handles one browser request to the callback server. Never logs the URL or its parameters.
    async def _handle_connection(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        status, message = "400 Bad Request", "Authorization failed"
        try:
            request_line = (await asyncio.wait_for(reader.readline(), timeout=10)).decode(errors="replace")
            parts = request_line.split()
            target = urlsplit(parts[1]) if len(parts) >= 2 and parts[0] == "GET" else None
            if target is None or target.path != "/callback":
                status, message = "404 Not Found", "Not found"
            else:
                try:
                    code_and_state = self.process_callback(parse_qs(target.query))
                except SwiggyAuthorizationError as error:
                    # A wrong state is just rejected, so a stray request cannot cancel the real login.
                    # Every other failure (denied, expired, no code) ends this attempt.
                    ends_attempt = "did not match" not in str(error)
                    if ends_attempt and self._result is not None and not self._result.done():
                        self._result.set_exception(error)
                else:
                    status, message = "200 OK", "Swiggy login received"
                    if self._result is not None and not self._result.done():
                        self._result.set_result(code_and_state)
        except (asyncio.TimeoutError, ConnectionError):
            pass
        finally:
            page = _html_page(message)
            writer.write(
                f"HTTP/1.1 {status}\r\nContent-Type: text/html\r\nContent-Length: {len(page)}\r\nConnection: close\r\n\r\n".encode() + page
            )
            try:
                await writer.drain()
            except ConnectionError:
                pass
            writer.close()

    # Stops the callback server but KEEPS the tokens (used after a successful login).
    async def stop_listener(self) -> None:
        if self._server is not None:
            self._server.close()
            await self._server.wait_closed()
            self._server = None
        self.attempt = None
        self._result = None

    # Stops the callback server and wipes every credential held by this session.
    async def close(self) -> None:
        await self.stop_listener()
        self.storage.clear()
