import uuid
from dataclasses import dataclass
from datetime import datetime

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session

from app.models.campus_drop import CampusDrop
from app.models.campus_pickup_point import CampusPickupPoint
from app.repositories.campus_drop_participant_repository import joined_by, joined_count_of


# Filters for the campus drop list, already checked by the API layer.
@dataclass
class DropFilters:
    status: str | None = None
    restaurant_id: str | None = None
    pickup_point_id: uuid.UUID | None = None
    limit: int = 20
    offset: int = 0


# One drop as read for display: the drop, its pickup point, its live participant count,
# and whether the viewing student is in it. Counted by PostgreSQL in the same query (no N+1).
@dataclass(frozen=True)
class DropView:
    drop: CampusDrop
    pickup_point: CampusPickupPoint
    participant_count: int
    is_joined_by_me: bool


# Database queries for the campus_drops table. No business rules live here.
class CampusDropRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Saves all pending changes.
    def commit(self) -> None:
        self.db.commit()

    # Undoes all pending changes.
    def rollback(self) -> None:
        self.db.rollback()

    # Adds a drop and flushes it so the database checks its constraints (the caller commits).
    def add(self, drop: CampusDrop) -> CampusDrop:
        self.db.add(drop)
        self.db.flush()
        return drop

    # True if an active (open or locked) drop already uses this restaurant, pickup point and pickup window.
    def active_slot_exists(
        self, restaurant_id: str, pickup_point_id: uuid.UUID, pickup_start: datetime, pickup_end: datetime
    ) -> bool:
        query = select(CampusDrop.id).where(
            CampusDrop.restaurant_id == restaurant_id,
            CampusDrop.pickup_point_id == pickup_point_id,
            CampusDrop.pickup_start == pickup_start,
            CampusDrop.pickup_end == pickup_end,
            CampusDrop.status.in_(("open", "locked")),
        )
        return self.db.scalar(query.limit(1)) is not None

    # Reads one drop of this campus without locking it, or None (fresh values, never from the session cache).
    def get_for_campus(self, drop_id: uuid.UUID, campus_id: uuid.UUID) -> CampusDrop | None:
        query = select(CampusDrop).where(CampusDrop.id == drop_id, CampusDrop.campus_id == campus_id)
        return self.db.scalar(query.execution_options(populate_existing=True))

    # Locks ONE drop row of this campus until the transaction ends (SELECT ... FOR UPDATE).
    # Other joins/leaves/finalizations of the same drop wait; other drops are not blocked.
    def lock_for_campus(self, drop_id: uuid.UUID, campus_id: uuid.UUID) -> CampusDrop | None:
        query = (
            select(CampusDrop)
            .where(CampusDrop.id == drop_id, CampusDrop.campus_id == campus_id)
            .with_for_update(of=CampusDrop)
            .execution_options(populate_existing=True)
        )
        return self.db.scalar(query)

    # Builds the base display query: drop + pickup point + participant count + "am I in it?".
    @staticmethod
    def _view_query(viewer_id: uuid.UUID) -> Select:
        return select(
            CampusDrop,
            CampusPickupPoint,
            joined_count_of(CampusDrop.id).label("participant_count"),
            joined_by(CampusDrop.id, viewer_id).label("is_joined_by_me"),
        ).join(CampusPickupPoint, CampusPickupPoint.id == CampusDrop.pickup_point_id)

    # Turns result rows into DropView objects.
    @staticmethod
    def _to_views(rows) -> list[DropView]:
        return [DropView(row[0], row[1], int(row[2]), bool(row[3])) for row in rows]

    # Reads one drop of this campus for display, or None (fresh values, never from the session cache).
    def get_view(self, drop_id: uuid.UUID, campus_id: uuid.UUID, viewer_id: uuid.UUID) -> DropView | None:
        query = self._view_query(viewer_id).where(CampusDrop.id == drop_id, CampusDrop.campus_id == campus_id)
        views = self._to_views(self.db.execute(query.execution_options(populate_existing=True)).all())
        return views[0] if views else None

    # Returns one page of the campus's drops (soonest pickup first) and the total matching the filters.
    def list_views(
        self, campus_id: uuid.UUID, viewer_id: uuid.UUID, filters: DropFilters
    ) -> tuple[list[DropView], int]:
        conditions = [CampusDrop.campus_id == campus_id]
        if filters.status:
            conditions.append(CampusDrop.status == filters.status)
        if filters.restaurant_id:
            conditions.append(CampusDrop.restaurant_id == filters.restaurant_id)
        if filters.pickup_point_id:
            conditions.append(CampusDrop.pickup_point_id == filters.pickup_point_id)
        total = self.db.scalar(select(func.count(CampusDrop.id)).where(*conditions)) or 0
        query = (
            self._view_query(viewer_id)
            .where(*conditions)
            .order_by(CampusDrop.pickup_start.asc(), CampusDrop.id.asc())
            .limit(filters.limit)
            .offset(filters.offset)
        )
        return self._to_views(self.db.execute(query).all()), total

    # Returns the drops of this campus that the student is currently in (soonest pickup first).
    def list_joined_by(self, campus_id: uuid.UUID, user_id: uuid.UUID) -> list[DropView]:
        query = (
            self._view_query(user_id)
            .where(CampusDrop.campus_id == campus_id, joined_by(CampusDrop.id, user_id))
            .order_by(CampusDrop.pickup_start.asc(), CampusDrop.id.asc())
        )
        return self._to_views(self.db.execute(query).all())
