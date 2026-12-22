import uuid
from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import Exists, ScalarSelect, delete, exists, func, literal, select
from sqlalchemy.dialects.postgresql import UUID, insert
from sqlalchemy.orm import Session

from app.models.campus_find import CampusFind
from app.models.campus_find_vote import CampusFindVote


# The vote numbers shown with a review: how many students found it helpful, and whether "I" did.
@dataclass(frozen=True)
class VoteSummary:
    helpful_count: int = 0
    is_helpful_by_me: bool = False


# SQL for "number of helpful votes of this review". Used inside bigger queries (one query, no N+1).
def helpful_count_of(find_id: Any) -> ScalarSelect[int]:
    return (
        select(func.count(CampusFindVote.id))
        .where(CampusFindVote.campus_find_id == find_id)
        .scalar_subquery()
    )


# SQL for "number of helpful votes of this review created at or after `since`" (used for trending).
def recent_helpful_count_of(find_id: Any, since: datetime) -> ScalarSelect[int]:
    return (
        select(func.count(CampusFindVote.id))
        .where(CampusFindVote.campus_find_id == find_id, CampusFindVote.created_at >= since)
        .scalar_subquery()
    )


# SQL for "has this student voted for this review?".
def voted_by(find_id: Any, user_id: uuid.UUID) -> Exists:
    return exists().where(CampusFindVote.campus_find_id == find_id, CampusFindVote.user_id == user_id)


# Database queries for the campus_find_votes table. No business rules and no Swiggy calls live here.
class CampusFindVoteRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Saves all pending changes.
    def commit(self) -> None:
        self.db.commit()

    # Undoes all pending changes.
    def rollback(self) -> None:
        self.db.rollback()

    # Adds this student's vote in ONE statement, and only if the review can receive it right now:
    # published, repeat-verified, in the student's campus, and written by someone else.
    # "ON CONFLICT DO NOTHING" makes repeated or simultaneous requests harmless: at most one vote exists.
    # Returns True if a new vote was stored, False if nothing was added.
    def add_if_eligible(self, find_id: uuid.UUID, user_id: uuid.UUID, campus_id: uuid.UUID) -> bool:
        eligible_review = select(
            literal(uuid.uuid4(), UUID(as_uuid=True)), CampusFind.id, literal(user_id, UUID(as_uuid=True))
        ).where(
            CampusFind.id == find_id,
            CampusFind.status == "published",
            CampusFind.repeat_purchase_verified.is_(True),
            CampusFind.campus_id == campus_id,
            CampusFind.user_id != user_id,
        )
        statement = (
            insert(CampusFindVote)
            .from_select(["id", "campus_find_id", "user_id"], eligible_review)
            .on_conflict_do_nothing(constraint="uq_campus_find_votes_find_user")
            .returning(CampusFindVote.id)
        )
        return self.db.execute(statement).first() is not None

    # Removes only THIS student's vote on this review (no error if there is none).
    def remove(self, find_id: uuid.UUID, user_id: uuid.UUID) -> None:
        self.db.execute(
            delete(CampusFindVote).where(CampusFindVote.campus_find_id == find_id, CampusFindVote.user_id == user_id)
        )

    # Counts a review's votes and checks whether this student voted, in one query.
    def summary(self, find_id: uuid.UUID, user_id: uuid.UUID) -> VoteSummary:
        row = self.db.execute(select(helpful_count_of(find_id), voted_by(find_id, user_id))).one()
        return VoteSummary(helpful_count=row[0], is_helpful_by_me=bool(row[1]))
