from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from app.models.pending_registration import PendingRegistration


# Database queries for pending (not yet verified) sign-ups. No business rules live here.
class PendingRegistrationRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Adds a new pending sign-up and flushes it so the database checks its constraints (the caller commits).
    def create(self, pending: PendingRegistration) -> PendingRegistration:
        self.db.add(pending)
        self.db.flush()
        return pending

    # Finds a pending sign-up by its challenge id and LOCKS its row until commit/rollback, so two requests
    # for the same challenge (two verifies, or a verify and a resend) run one after the other.
    def get_for_update(self, challenge_id: str) -> PendingRegistration | None:
        statement = select(PendingRegistration).where(PendingRegistration.challenge_id == challenge_id).with_for_update()
        return self.db.scalar(statement)

    # Deletes one pending sign-up by its challenge id (used when an email could not be sent).
    def delete_by_challenge(self, challenge_id: str) -> None:
        self.db.execute(delete(PendingRegistration).where(PendingRegistration.challenge_id == challenge_id))

    # Deletes every pending sign-up for an email (after that email's account was created).
    def delete_for_email(self, email: str) -> None:
        self.db.execute(delete(PendingRegistration).where(PendingRegistration.email == email))

    # Safe cleanup: deletes ONLY pending sign-ups that started before the cutoff. Users are never touched.
    def delete_created_before(self, cutoff: datetime) -> int:
        result = self.db.execute(delete(PendingRegistration).where(PendingRegistration.created_at < cutoff))
        return result.rowcount or 0
