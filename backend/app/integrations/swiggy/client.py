import asyncio
import json
import time
from contextlib import AsyncExitStack
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any

import httpx
import re
from mcp import ClientSession
from mcp.client.auth import OAuthFlowError, OAuthRegistrationError, OAuthTokenError
from mcp.shared.exceptions import McpError
from mcp.client.streamable_http import streamablehttp_client

from app.exceptions.swiggy_exceptions import (
    SwiggyAuthorizationError,
    SwiggyAuthRequiredError,
    SwiggyInvalidResponseError,
    SwiggyRateLimitError,
    SwiggyTimeoutError,
    SwiggyToolError,
    SwiggyToolNotAllowedError,
    SwiggyUnavailableError,
)
from app.integrations.swiggy import timing

# Only these read-only tools may ever be called.
# Cart, order-placement, payment, coupon and address-changing tools are deliberately NOT in these lists.
DISCOVERY_TOOLS = frozenset({"search_restaurants", "get_restaurant_menu", "search_menu"})
# Read-only tools for the student's own order history (get_addresses is used only to find an address id).
ORDER_HISTORY_TOOLS = frozenset({"get_addresses", "get_food_orders", "get_food_order_details"})
ALLOWED_TOOLS = DISCOVERY_TOOLS | ORDER_HISTORY_TOOLS

# Observed on the live server: get_food_order_details answers with plain labelled text (and an empty
# structuredContent) instead of the documented JSON. Only tools listed here may return plain text; the
# text is handed back under this key and the adapter parses it. Every other tool must return structured data.
PLAIN_TEXT_TOOLS = frozenset({"get_food_order_details"})
PLAIN_TEXT_KEY = "__plain_text__"

# JSON-RPC code Swiggy uses for "unauthenticated or expired".
AUTH_ERROR_CODE = -32001
# JSON-RPC code Swiggy documents for "too-many-requests / method-not-allowed" (the MCP form of HTTP 429).
# The same number is shared with method-not-allowed, so the message decides (Swiggy has no symbolic code).
RATE_LIMIT_ERROR_CODE = -32000
# Words that mark a rate-limit message (from Swiggy or from the HTTP layer underneath).
_RATE_LIMIT_WORDS = re.compile(r"rate.?limit|too many requests|\b429\b", re.IGNORECASE)


# Reads a Retry-After header: either whole seconds ("120") or an HTTP date. Returns seconds, or None.
# Swiggy documents the header but not its format, so both standard forms are accepted.
def parse_retry_after(value: str | None) -> float | None:
    if not value:
        return None
    value = value.strip()
    if value.isdigit():
        return float(value)
    try:
        moment = parsedate_to_datetime(value)
    except (TypeError, ValueError):
        return None
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return max(0.0, (moment - datetime.now(timezone.utc)).total_seconds())


# True when a JSON-RPC error is Swiggy's rate-limit error: code -32000 unless it says "method not allowed",
# or any message that talks about a rate limit. Unclear -32000 errors count as rate limits (the safe choice).
def is_rate_limit_rpc_error(code: object, message: str) -> bool:
    if code == RATE_LIMIT_ERROR_CODE:
        return "method not allowed" not in message.lower()
    return bool(_RATE_LIMIT_WORDS.search(message))


# Digs through (nested) ExceptionGroups and returns the real underlying errors.
def _flatten_errors(error: BaseException) -> list[BaseException]:
    if isinstance(error, BaseExceptionGroup):
        flat: list[BaseException] = []
        for inner in error.exceptions:
            flat.extend(_flatten_errors(inner))
        return flat
    return [error]


# Shortens an error message and hides anything that looks like a code or token.
def _sanitize_message(text: str, limit: int = 300) -> str:
    cleaned = re.sub(r"[A-Za-z0-9_\-\.]{30,}", "[redacted]", text)
    return cleaned[:limit]


# Describes each line of a plain-text answer WITHOUT its values: known labels are kept ("Order total"),
# their values become "<N chars>", and other lines show only their layout (letters -> a/A, digits -> 9).
def _text_outline(text: str, max_lines: int = 40) -> list[str]:
    outline: list[str] = []
    for line in [ln.strip() for ln in text.splitlines() if ln.strip()][:max_lines]:
        label, separator, value = line.partition(":")
        clean_label = re.sub(r"\d+", "#", label.strip())
        if separator and len(clean_label) <= 30 and len(clean_label.split()) <= 4 and re.fullmatch(r"[A-Za-z #_/&()-]+", clean_label):
            outline.append(f"{clean_label}: <{len(value.strip())} chars>")
        else:
            outline.append(f"<line {len(line)} chars shape={_mask_shape(line)}>")
    return outline


# Turns text into its "shape" only: letters become a/A, digits become 9, repeats are squeezed.
# Punctuation and layout stay visible; real words and numbers never do.
def _mask_shape(line: str, limit: int = 160) -> str:
    masked = re.sub(r"[A-Z]", "A", re.sub(r"[a-z]", "a", re.sub(r"\d", "9", line)))
    return re.sub(r"(.)\1+", r"\1\1", masked)[:limit]


# Describes the FORM of a tool result for debugging: block kinds and sizes, an outline of any plain text,
# and whether structuredContent is missing, empty or filled. It never includes any values.
def _describe_result(result: Any) -> str:
    structured = getattr(result, "structuredContent", None)
    if structured is None:
        structured_text = "missing"
    elif isinstance(structured, dict):
        structured_text = "empty dict" if not structured else f"dict with keys {sorted(structured)[:20]}"
    else:
        structured_text = type(structured).__name__
    blocks = []
    for block in getattr(result, "content", None) or []:
        text = getattr(block, "text", None)
        if isinstance(text, str) and text:
            first = text.lstrip()[:1]
            kind = "{" if first == "{" else "[" if first == "[" else "letter" if first.isalpha() else "digit" if first.isdigit() else "other"
            blocks.append(f"{type(block).__name__}:text len={len(text)} starts_with={kind} outline={_text_outline(text)}")
        else:
            blocks.append(type(block).__name__)
    return f"structuredContent={structured_text}, isError={getattr(result, 'isError', None)}, content={blocks}"


# Converts any low-level error into one of our own Swiggy errors (never leaks tokens or bodies).
def translate_error(error: BaseException) -> Exception:
    for leaf in _flatten_errors(error):
        if isinstance(leaf, (SwiggyAuthorizationError, SwiggyAuthRequiredError, SwiggyTimeoutError, SwiggyUnavailableError,
                             SwiggyInvalidResponseError, SwiggyToolError, SwiggyToolNotAllowedError, SwiggyRateLimitError)):
            return leaf
        if isinstance(leaf, (OAuthFlowError, OAuthRegistrationError, OAuthTokenError)):
            return SwiggyAuthRequiredError(f"Swiggy authorization failed: {_sanitize_message(str(leaf))}")
        if isinstance(leaf, (TimeoutError, httpx.TimeoutException)):
            return SwiggyTimeoutError("Swiggy did not respond in time")
        if isinstance(leaf, httpx.HTTPStatusError):
            status = leaf.response.status_code
            if status in (401, 403, 419):
                return SwiggyAuthRequiredError("Swiggy requires a valid access token")
            if status == 504:
                return SwiggyTimeoutError("Swiggy did not respond in time")
            # Only the parsed number of seconds is kept from Retry-After; never other headers or bodies.
            retry_after = parse_retry_after(leaf.response.headers.get("retry-after"))
            wait_hint = f", retry after {retry_after:.0f}s" if retry_after is not None else ""
            if status == 429:  # Swiggy's documented rate-limit answer
                return SwiggyRateLimitError(f"Swiggy is limiting requests (HTTP 429{wait_hint})", retry_after)
            # Keep the HTTP status (and Retry-After, if any) in our message so the server log shows WHY.
            return SwiggyUnavailableError(f"Swiggy is unavailable (HTTP {status}{wait_hint})")
        if isinstance(leaf, McpError):
            code = getattr(leaf.error, "code", None)
            text = str(getattr(leaf.error, "message", ""))
            if code == AUTH_ERROR_CODE or "401" in text or "Unauthorized" in text:
                return SwiggyAuthRequiredError("Swiggy requires a valid access token")
            if is_rate_limit_rpc_error(code, text):  # the MCP form of a 429 (JSON-RPC -32000)
                return SwiggyRateLimitError(f"Swiggy is limiting requests (JSON-RPC {code})")
            if "timed out" in text.lower():
                return SwiggyTimeoutError("Swiggy did not respond in time")
            return SwiggyUnavailableError("Swiggy returned a protocol error")
        if isinstance(leaf, (httpx.TransportError, OSError)):
            return SwiggyUnavailableError("Could not connect to Swiggy")
        if isinstance(leaf, (RuntimeError, ValueError)) and "structured" in str(leaf).lower():
            return SwiggyInvalidResponseError("Swiggy returned an invalid tool response")
    return SwiggyUnavailableError("Unexpected error while talking to Swiggy")


# A small reusable client for the Swiggy Food MCP server (Streamable HTTP).
# Use it as: "async with SwiggyMcpClient(...) as client:" so the connection is always closed.
class SwiggyMcpClient:
    # Remembers the server address, timeout and (optional) Swiggy OAuth access token.
    # "auth" can be an OAuth provider that logs in and refreshes tokens for this one session.
    def __init__(
        self,
        url: str,
        timeout_seconds: float,
        access_token: str | None = None,
        auth: httpx.Auth | None = None,
    ) -> None:
        self._url = url
        self._timeout_seconds = timeout_seconds
        self._access_token = access_token
        self._auth = auth
        self._exit_stack = AsyncExitStack()
        self._session: ClientSession | None = None
        self._available_tools: set[str] | None = None
        # False when this client is a SHARED session owned by a background task (see persistent_session.py):
        # then a failed tool call must not close the connection itself, because only the owner task that
        # opened it may close it. The owner closes it instead.
        self.close_on_failure = True
        # The error (if any) raised while the connection was closed. It often holds the real cause of a failure.
        self.last_close_error: BaseException | None = None

    # Opens the connection and initializes the MCP session when entering "async with".
    async def __aenter__(self) -> "SwiggyMcpClient":
        await self.initialize()
        return self

    # Always closes the connection when leaving "async with", even after an error.
    async def __aexit__(self, *exc_info: object) -> None:
        await self.close()

    # Connects to Swiggy and runs the MCP "initialize" handshake (timed as "mcp_initialize").
    async def initialize(self) -> None:
        # With no token we send no Authorization header (a "guest" attempt); Swiggy decides.
        headers = {"Authorization": f"Bearer {self._access_token}"} if self._access_token else None
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._timeout_seconds):
                read_stream, write_stream, _ = await self._exit_stack.enter_async_context(
                    streamablehttp_client(
                        self._url,
                        headers=headers,
                        timeout=self._timeout_seconds,
                        sse_read_timeout=self._timeout_seconds,
                        auth=self._auth,
                    )
                )
                self._session = await self._exit_stack.enter_async_context(
                    ClientSession(
                        read_stream,
                        write_stream,
                        read_timeout_seconds=timedelta(seconds=self._timeout_seconds),
                    )
                )
                await self._session.initialize()
        except BaseException as error:
            raise await self._failure(error) from None  # initialize always runs in the opening task, so it may close
        timing.record("mcp_initialize", started)

    # Asks Swiggy which tools exist (these are the tools this user may use) and remembers the names.
    # The names are kept for this client's whole life, so a reused session asks only once (timed as "list_tools").
    async def list_tools(self) -> list[str]:
        session = self._require_session()
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._timeout_seconds):
                result = await session.list_tools()
        except BaseException as error:
            raise await self._failure(error, may_close=self.close_on_failure) from None
        timing.record("list_tools", started)
        self._available_tools = {tool.name for tool in result.tools}
        return sorted(self._available_tools)

    # Calls one allowed read-only tool and returns its machine-readable result (structuredContent).
    # The allow-list check comes first, before any network call (timed as "tool:<name>").
    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        if tool_name not in ALLOWED_TOOLS:
            raise SwiggyToolNotAllowedError(f"Tool '{tool_name}' is not an allowed read-only tool")
        session = self._require_session()
        if self._available_tools is None:
            await self.list_tools()
        if tool_name not in (self._available_tools or set()):
            raise SwiggyUnavailableError(f"Swiggy does not offer the tool '{tool_name}' for this connection")
        started = time.perf_counter()
        try:
            async with asyncio.timeout(self._timeout_seconds):
                result = await session.call_tool(
                    tool_name,
                    arguments,
                    read_timeout_seconds=timedelta(seconds=self._timeout_seconds),
                )
        except BaseException as error:
            raise await self._failure(error, may_close=self.close_on_failure) from None
        timing.record(f"tool:{tool_name}", started)
        return self._read_result(result, allow_plain_text=tool_name in PLAIN_TEXT_TOOLS)

    # Closes the session and the HTTP connection. Safe to call more than once.
    async def close(self) -> None:
        await self._close_and_collect_error()

    # Closes everything and returns any error raised while closing (instead of raising it).
    # The error is also kept in last_close_error, so the owner of a shared session can report the real cause.
    async def _close_and_collect_error(self) -> BaseException | None:
        collected: BaseException | None = None
        try:
            await self._exit_stack.aclose()
        except BaseException as error:
            collected = error
        self._session = None
        if collected is not None:
            self.last_close_error = collected
        return collected

    # Handles a failed operation and returns our own error to raise.
    # The SDK often reports a failed HTTP request as a plain cancellation; the real cause
    # (for example "401 Unauthorized") is only raised while closing, so we read it from there.
    # With may_close=False (a shared session) nothing is closed here: a cancellation is passed on unchanged
    # (it came from outside, because the transport belongs to the owner task), and any other error is translated.
    async def _failure(self, error: BaseException, may_close: bool = True) -> BaseException:
        if not may_close:
            if isinstance(error, (KeyboardInterrupt, asyncio.CancelledError)):
                return error
            return translate_error(error)
        close_error = await self._close_and_collect_error()
        if isinstance(error, KeyboardInterrupt):
            return error
        if isinstance(error, asyncio.CancelledError):
            if close_error is None:
                return error  # a genuine cancellation from outside: let it pass through
            return translate_error(close_error)
        return translate_error(error)

    # Returns the open session, or fails if initialize() was not called.
    def _require_session(self) -> ClientSession:
        if self._session is None:
            raise SwiggyUnavailableError("Swiggy MCP session is not open")
        return self._session

    # Checks the tool result for errors and returns its structured data (structuredContent, or a JSON
    # text block). Plain non-JSON text is returned under PLAIN_TEXT_KEY only when allow_plain_text is True.
    @staticmethod
    def _read_result(result: Any, allow_plain_text: bool = False) -> dict[str, Any]:
        payload = getattr(result, "structuredContent", None)
        plain_texts: list[str] = []
        if not payload:  # missing OR an empty dict: look for the documented JSON envelope in the text blocks
            for block in getattr(result, "content", None) or []:
                text = getattr(block, "text", None)
                if text:
                    plain_texts.append(text)
                    try:
                        payload = json.loads(text)
                    except ValueError:
                        payload = None
                    if isinstance(payload, dict):
                        break
            if not isinstance(payload, dict) and allow_plain_text and plain_texts and not getattr(result, "isError", False):
                return {PLAIN_TEXT_KEY: "\n".join(plain_texts)}
        if getattr(result, "isError", False) or (isinstance(payload, dict) and payload.get("success") is False):
            # Swiggy's own short error text (documented as error.message) helps debugging; it is truncated
            # and long token-like strings are hidden. It goes to server logs only, never to API clients.
            error_info = payload.get("error") if isinstance(payload, dict) else None
            reason = error_info.get("message") if isinstance(error_info, dict) else None
            suffix = f": {_sanitize_message(str(reason), 200)}" if reason else ""
            if reason and _RATE_LIMIT_WORDS.search(str(reason)):  # a tool answer that says we are rate limited
                raise SwiggyRateLimitError(f"Swiggy is limiting requests{suffix}")
            raise SwiggyToolError(f"Swiggy could not complete the request{suffix}")
        if not isinstance(payload, dict):
            raise SwiggyInvalidResponseError(f"Swiggy returned no structured result ({_describe_result(result)})")
        return payload
