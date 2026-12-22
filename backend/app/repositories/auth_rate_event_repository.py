from datetime import datetime

from sqlalchemy import delete, func, select, text
from sqlalchemy.orm import Session

from app.models.auth_rate_event import AuthRateEvent


# Database queries for counted sign-up actions (abuse limits). No business rules live here.
class AuthRateEventRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Takes PostgreSQL transaction-level advisory locks for these (action, key) pairs, in a fixed order so two
    # requests can never wait on each other in a circle. Held until commit/rollback, so "count, then add" for the
    # same email or IP cannot interleave between concurrent requests (no one can slip past a limit).
    def lock_keys(self, keys: list[tuple[str, str]]) -> None:
        for action, key_digest in sorted(set(keys)):
            self.db.execute(text("SELECT pg_advisory_xact_lock(hashtextextended(:lock_key, 0))"),
                            {"lock_key": f"{action}:{key_digest}"})

    # Counts the events for one action and key since a moment in time.
    def count_since(self, action: str, key_digest: str, since: datetime) -> int:
        statement = select(func.count()).select_from(AuthRateEvent).where(
            AuthRateEvent.action == action, AuthRateEvent.key_digest == key_digest, AuthRateEvent.created_at >= since
        )
        return self.db.scalar(statement) or 0

    # Returns the time of the oldest event for one action and key since a moment (to compute the wait), or None.
    def oldest_since(self, action: str, key_digest: str, since: datetime) -> datetime | None:
        statement = select(func.min(AuthRateEvent.created_at)).where(
            AuthRateEvent.action == action, AuthRateEvent.key_digest == key_digest, AuthRateEvent.created_at >= since
        )
        return self.db.scalar(statement)

    # Records one event (the caller commits).
    def add(self, action: str, key_digest: str, at: datetime) -> None:
        self.db.add(AuthRateEvent(action=action, key_digest=key_digest, created_at=at))
        self.db.flush()

    # Safe cleanup: deletes ONLY events older than the cutoff (they no longer count for any limit).
    def delete_before(self, cutoff: datetime) -> int:
        result = self.db.execute(delete(AuthRateEvent).where(AuthRateEvent.created_at < cutoff))
        return result.rowcount or 0
