import uuid
from typing import Any

from sqlalchemy import Exists, ScalarSelect, exists, func, select
from sqlalchemy.orm import Session

from app.models.campus_drop_participant import CampusDropParticipant


# SQL for "number of students currently in this drop" (only "joined" rows count). Used inside bigger queries.
def joined_count_of(drop_id: Any) -> ScalarSelect[int]:
    return (
        select(func.count(CampusDropParticipant.id))
        .where(CampusDropParticipant.campus_drop_id == drop_id, CampusDropParticipant.status == "joined")
        .scalar_subquery()
    )


# SQL for "is this student currently in this drop?".
def joined_by(drop_id: Any, user_id: uuid.UUID) -> Exists:
    return exists().where(
        CampusDropParticipant.campus_drop_id == drop_id,
        CampusDropParticipant.user_id == user_id,
        CampusDropParticipant.status == "joined",
    )


# Database queries for the campus_drop_participants table. No business rules live here.
class CampusDropParticipantRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Finds this student's participation row for this drop (joined or left), or None.
    def get(self, drop_id: uuid.UUID, user_id: uuid.UUID) -> CampusDropParticipant | None:
        query = select(CampusDropParticipant).where(
            CampusDropParticipant.campus_drop_id == drop_id, CampusDropParticipant.user_id == user_id
        )
        return self.db.scalar(query.execution_options(populate_existing=True))

    # Counts the students currently in this drop.
    def count_joined(self, drop_id: uuid.UUID) -> int:
        return self.db.scalar(select(joined_count_of(drop_id))) or 0

    # Adds a new participation row and flushes it (the caller commits).
    def add(self, participant: CampusDropParticipant) -> CampusDropParticipant:
        self.db.add(participant)
        self.db.flush()
        return participant
