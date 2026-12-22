"""One long-lived MCP session for one connected student, owned by ONE background task (Task 09A).

Why an owner task: the MCP SDK opens its HTTP stream and its session with async context managers
(anyio task groups). Those must be entered AND exited by the SAME task. So a single owner task opens
the session, waits, and is the only task that ever closes it. Request tasks only send tool calls
through the open session; they never open or close it.

If the connection fails underneath (for example the login expired), the SDK cancels the OWNER task.
The owner then closes the session, reads the real cause from the close, and stores it. A request that
is waiting on a call watches the owner too, so it gets that real cause at once instead of a long timeout.

The session is used only by SwiggyConnectionManager (see connection_manager.py), always while the
student's per-user lock is held.
"""

import asyncio
import time
from collections.abc import Callable
from typing import Any

from app.exceptions.swiggy_exceptions import SwiggyUnavailableError
from app.integrations.swiggy import timing
from app.integrations.swiggy.client import SwiggyMcpClient, translate_error


# Reads a finished helper task's result so Python never warns that its error was "never retrieved".
def _consume_result(task: asyncio.Future[Any]) -> None:
    if not task.cancelled():
        task.exception()


# One open MCP session that stays open between requests until it is closed, idle too long, or broken.
class PersistentMcpSession:
    # Remembers how to build the (shared) client and how long the session may sit unused.
    def __init__(self, client_factory: Callable[[], SwiggyMcpClient], idle_seconds: float) -> None:
        self._client_factory = client_factory
        self._idle_seconds = idle_seconds
        self._client: SwiggyMcpClient | None = None
        self._owner: asyncio.Task[None] | None = None
        self._ready = asyncio.Event()
        self._stop = asyncio.Event()
        self._failure: BaseException | None = None
        self._last_used = time.monotonic()
        self._active_calls = 0
        self.calls_served = 0  # how many tool calls this one session answered (for tests and measurements)

    # The real reason the session failed (found by the owner while opening or closing), or None.
    @property
    def failure(self) -> BaseException | None:
        return self._failure

    # True while the session is open and can take tool calls.
    @property
    def is_usable(self) -> bool:
        return (
            self._client is not None
            and self._owner is not None
            and not self._owner.done()
            and not self._stop.is_set()
        )

    # Starts the owner task and waits until the session is open. If opening failed, raises the real reason.
    async def open(self) -> None:
        self._owner = asyncio.create_task(self._own(), name="swiggy-mcp-session-owner")
        await self._ready.wait()
        if self._client is None:
            raise self._failure or SwiggyUnavailableError("Could not open a Swiggy session")

    # The owner task: opens the session, waits until asked to stop (or idle, or broken), then closes it.
    # Opening and closing both happen HERE, in this one task, as the MCP SDK requires.
    async def _own(self) -> None:
        client = self._client_factory()
        started = time.perf_counter()
        try:
            await client.__aenter__()  # on failure the client closes itself in this task and translates the error
        except BaseException as error:
            self._failure = error
            self._ready.set()
            return
        timing.record("session_open", started)
        self._client = client
        self._ready.set()
        try:
            await self._wait_until_done()
        except asyncio.CancelledError:
            pass  # the SDK cancelled us because the connection broke (or the app is stopping): close below
        finally:
            self._stop.set()
            await client.__aexit__(None, None, None)  # close in the SAME task that opened it
            close_error = getattr(client, "last_close_error", None)
            if close_error is not None and self._failure is None:
                self._failure = translate_error(close_error)

    # Waits until close() is asked for, or until the session has been unused for too long.
    # While a call is running it never counts as idle; it just checks again later.
    async def _wait_until_done(self) -> None:
        while not self._stop.is_set():
            unused_for = time.monotonic() - self._last_used
            if self._active_calls == 0 and unused_for >= self._idle_seconds:
                return  # idle cleanup: the next request opens a fresh session
            remaining = self._idle_seconds - unused_for if self._active_calls == 0 else self._idle_seconds
            wait_seconds = max(remaining, 0.05)
            try:
                await asyncio.wait_for(self._stop.wait(), timeout=wait_seconds)
            except TimeoutError:
                continue

    # Sends one tool call through the open session. If the session breaks meanwhile, the owner's real
    # reason is raised at once. Tool calls never open or close the session themselves.
    async def call_tool(self, tool_name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        client, owner = self._client, self._owner
        if client is None or owner is None or not self.is_usable:
            raise SwiggyUnavailableError("Swiggy session is closed")
        self._active_calls += 1
        self._last_used = time.monotonic()
        call = asyncio.ensure_future(client.call_tool(tool_name, arguments))
        try:
            done, _ = await asyncio.wait({call, owner}, return_when=asyncio.FIRST_COMPLETED)
            if call in done:
                self.calls_served += 1
                return call.result()  # a translated SwiggyError is raised from here unchanged
            raise self._failure or SwiggyUnavailableError("Swiggy session closed")
        finally:
            self._active_calls -= 1
            self._last_used = time.monotonic()
            if not call.done():
                call.cancel()  # the request was cancelled or the session ended: drop the unfinished call
            call.add_done_callback(_consume_result)

    # Asks the owner task to close the session, without waiting (safe from non-async code).
    def request_close(self) -> None:
        self._stop.set()

    # Asks the owner task to close the session and waits until it has finished closing.
    async def close(self) -> None:
        self._stop.set()
        if self._owner is not None and not self._owner.done():
            await asyncio.wait({self._owner})
