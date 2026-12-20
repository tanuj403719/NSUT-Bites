"""Temporary order references, kept in memory only.

A student can only open an order whose reference was issued to THEM when THEY listed their own
history. A reference is tied to the user and to their current Swiggy connection, expires after a
short time, and disappears when the connection ends. Only the reference -> provider order id
mapping is kept (never the order history itself).

The same (user, connection, order) always gets the SAME reference while it is still valid, so
listing the history twice returns identical references and older links keep working.
"""

import itertools
import secrets
import time
import uuid
from dataclasses import dataclass

from app.exceptions.swiggy_exceptions import SwiggyOrderReferenceError

ORDER_REF_TTL_SECONDS = 900.0  # 15 minutes of inactivity; listing the order again extends it
ORDER_REF_MAX_LIFETIME_SECONDS = 7200.0  # hard limit: a reference never lives longer than 2 hours
MAX_REFS_PER_USER = 100


# What one reference points to, and who may use it.
@dataclass
class OrderReference:
    user_id: uuid.UUID
    connection_id: uuid.UUID | None  # None for mock data (there is no Swiggy connection)
    order_id: str
    expires_at: float
    created_at: float
    sequence: int  # issue order, used to find the truly oldest reference (timestamps can tie)


# Issues and checks temporary order references.
class OrderReferenceStore:
    # Starts empty.
    def __init__(self) -> None:
        self._refs: dict[str, OrderReference] = {}
        self._index: dict[tuple[uuid.UUID, uuid.UUID | None, str], str] = {}  # (user, connection, order) -> ref
        self._counter = itertools.count(1)

    # Forgets one reference everywhere.
    def _remove(self, ref: str) -> None:
        entry = self._refs.pop(ref, None)
        if entry is not None and self._index.get((entry.user_id, entry.connection_id, entry.order_id)) == ref:
            del self._index[(entry.user_id, entry.connection_id, entry.order_id)]

    # Removes every reference that has expired.
    def _purge_expired(self) -> None:
        now = time.monotonic()
        for ref in [r for r, entry in self._refs.items() if entry.expires_at <= now]:
            self._remove(ref)

    # Returns a reference for each order id: the existing one if it is still valid (its expiry is
    # extended, but never past the hard lifetime limit), otherwise a new random one.
    def issue(self, user_id: uuid.UUID, connection_id: uuid.UUID | None, order_ids: list[str]) -> list[str]:
        self._purge_expired()
        now = time.monotonic()
        refs: list[str] = []
        for order_id in order_ids:
            key = (user_id, connection_id, order_id)
            existing = self._index.get(key)
            entry = self._refs.get(existing) if existing else None
            if existing and entry is not None and entry.created_at + ORDER_REF_MAX_LIFETIME_SECONDS > now:
                entry.expires_at = min(now + ORDER_REF_TTL_SECONDS, entry.created_at + ORDER_REF_MAX_LIFETIME_SECONDS)
                refs.append(existing)
                continue
            if existing:
                self._remove(existing)  # reached its hard limit: retire it and issue a fresh one
            ref = secrets.token_urlsafe(16)
            self._refs[ref] = OrderReference(user_id, connection_id, order_id, now + ORDER_REF_TTL_SECONDS, now, next(self._counter))
            self._index[key] = ref
            refs.append(ref)
        # Keep memory bounded: drop this user's oldest references, but never the ones just returned.
        returned = set(refs)
        others = sorted((e.sequence, r) for r, e in self._refs.items() if e.user_id == user_id and r not in returned)
        overflow = len(others) + len(returned) - MAX_REFS_PER_USER
        for _, old_ref in others[: max(0, overflow)]:
            self._remove(old_ref)
        return refs

    # Returns the provider order id for a reference, or raises one generic error for ANY problem
    # (unknown, expired, someone else's, or from an older connection), so nothing is revealed.
    def resolve(self, user_id: uuid.UUID, connection_id: uuid.UUID | None, ref: str) -> str:
        self._purge_expired()
        entry = self._refs.get(ref)
        if entry is None or entry.user_id != user_id or entry.connection_id != connection_id:
            raise SwiggyOrderReferenceError("Unknown or expired order reference")
        return entry.order_id

    # Forgets every reference that belongs to this user (on disconnect, expiry or replacement).
    def clear_user(self, user_id: uuid.UUID) -> None:
        for ref in [r for r, entry in self._refs.items() if entry.user_id == user_id]:
            self._remove(ref)

    # Forgets everything (application shutdown).
    def clear_all(self) -> None:
        self._refs.clear()
        self._index.clear()

    # How many references exist for a user (used by tests).
    def count_for(self, user_id: uuid.UUID) -> int:
        return sum(1 for entry in self._refs.values() if entry.user_id == user_id)


# The single in-memory store used by the app (single worker, local development).
order_reference_store = OrderReferenceStore()
