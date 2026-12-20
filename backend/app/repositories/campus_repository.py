import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campus import Campus


# Database queries for the campuses table. No business rules live here.
class CampusRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Finds a campus by its id, or returns None.
    def get_by_id(self, campus_id: uuid.UUID) -> Campus | None:
        return self.db.get(Campus, campus_id)

    # Finds a campus by its slug (like "nsut"), or returns None.
    def get_by_slug(self, slug: str) -> Campus | None:
        return self.db.scalar(select(Campus).where(Campus.slug == slug))

    # Adds a new campus and flushes it (the caller commits).
    def create(self, campus: Campus) -> Campus:
        self.db.add(campus)
        self.db.flush()
        return campus
