import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campus_pickup_point import CampusPickupPoint


# Database queries for the campus_pickup_points table. No business rules live here.
class CampusPickupPointRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Saves all pending changes.
    def commit(self) -> None:
        self.db.commit()

    # Undoes all pending changes.
    def rollback(self) -> None:
        self.db.rollback()

    # Adds a pickup point and flushes it so the database checks its constraints (the caller commits).
    def add(self, pickup_point: CampusPickupPoint) -> CampusPickupPoint:
        self.db.add(pickup_point)
        self.db.flush()
        return pickup_point

    # True if the campus already has a pickup point with this normalized name.
    def name_exists(self, campus_id: uuid.UUID, normalized_name: str) -> bool:
        query = select(CampusPickupPoint.id).where(
            CampusPickupPoint.campus_id == campus_id, CampusPickupPoint.normalized_name == normalized_name
        )
        return self.db.scalar(query.limit(1)) is not None

    # Finds a pickup point of this campus (active or not), or None.
    def get_for_campus(self, point_id: uuid.UUID, campus_id: uuid.UUID) -> CampusPickupPoint | None:
        query = select(CampusPickupPoint).where(
            CampusPickupPoint.id == point_id, CampusPickupPoint.campus_id == campus_id
        )
        return self.db.scalar(query)

    # Returns the campus's active pickup points, sorted by name.
    def list_active(self, campus_id: uuid.UUID) -> list[CampusPickupPoint]:
        query = (
            select(CampusPickupPoint)
            .where(CampusPickupPoint.campus_id == campus_id, CampusPickupPoint.is_active.is_(True))
            .order_by(CampusPickupPoint.normalized_name, CampusPickupPoint.id)
        )
        return list(self.db.scalars(query).all())
