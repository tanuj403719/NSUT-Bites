import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta

from sqlalchemy import func, or_, select, update
from sqlalchemy.orm import Session

from app.models.campus_find import CampusFind
from app.repositories.campus_find_vote_repository import (
    VoteSummary,
    helpful_count_of,
    recent_helpful_count_of,
    voted_by,
)


# Feed filters already checked by the API layer.
@dataclass
class FeedFilters:
    max_price_paise: int | None = None
    max_order_total_paise: int | None = None
    min_rating: int | None = None
    query: str | None = None
    sort: str = "latest"  # latest, price_low_to_high, rating_high_to_low, most_helpful or trending
    limit: int = 20
    offset: int = 0


# Escapes %, _ and \ so a search text is matched literally inside LIKE.
def _like_pattern(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


# Database queries for the campus_finds table. No business rules and no Swiggy calls live here.
class CampusFindRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Ends the current (read-only) transaction so nothing stays open while we wait for Swiggy.
    def end_transaction(self) -> None:
        self.db.commit()

    # Saves all pending changes.
    def commit(self) -> None:
        self.db.commit()

    # Undoes all pending changes (used after a failed insert).
    def rollback(self) -> None:
        self.db.rollback()

    # Adds a new Campus Find and flushes it so the database checks its constraints (the caller commits).
    def add(self, campus_find: CampusFind) -> CampusFind:
        self.db.add(campus_find)
        self.db.flush()
        return campus_find

    # True if this student already has a review for this dish (same normalized name, or same item id).
    def has_duplicate(self, user_id: uuid.UUID, restaurant_id: str, normalized_dish_name: str, item_id: str | None) -> bool:
        same_dish = CampusFind.normalized_dish_name == normalized_dish_name
        if item_id:
            same_dish = or_(same_dish, CampusFind.item_id == item_id)
        query = select(CampusFind.id).where(
            CampusFind.user_id == user_id, CampusFind.restaurant_id == restaurant_id, same_dish
        )
        return self.db.scalar(query.limit(1)) is not None

    # Finds a Campus Find that belongs to this student, or returns None (always reads fresh values).
    def get_owned(self, find_id: uuid.UUID, user_id: uuid.UUID) -> CampusFind | None:
        query = select(CampusFind).where(CampusFind.id == find_id, CampusFind.user_id == user_id)
        return self.db.scalar(query.execution_options(populate_existing=True))

    # Finds a Campus Find this student may see: their own, or a published one from their campus.
    def get_visible(self, find_id: uuid.UUID, user_id: uuid.UUID, campus_id: uuid.UUID) -> CampusFind | None:
        query = select(CampusFind).where(
            CampusFind.id == find_id,
            or_(
                CampusFind.user_id == user_id,
                (CampusFind.status == "published") & (CampusFind.campus_id == campus_id),
            ),
        )
        return self.db.scalar(query)

    # Returns one page of published posts from one campus (each with its vote numbers for this viewer),
    # plus the total number of posts that match the filters. Votes are counted and sorted in PostgreSQL,
    # in the same query as the posts, so there is no extra query per post.
    # `trending_since` is the start of the trending window (votes at or after it count as recent).
    def list_feed(
        self, campus_id: uuid.UUID, viewer_id: uuid.UUID, filters: FeedFilters, trending_since: datetime
    ) -> tuple[list[tuple[CampusFind, VoteSummary]], int]:
        query = select(CampusFind).where(
            CampusFind.campus_id == campus_id,
            CampusFind.status == "published",
            CampusFind.repeat_purchase_verified.is_(True),
        )
        if filters.max_price_paise is not None:
            # Unknown dish prices are left out of a dish-price budget filter.
            query = query.where(CampusFind.item_price_paise.is_not(None), CampusFind.item_price_paise <= filters.max_price_paise)
        if filters.max_order_total_paise is not None:
            query = query.where(CampusFind.order_total_paise <= filters.max_order_total_paise)
        if filters.min_rating is not None:
            query = query.where(CampusFind.rating >= filters.min_rating)
        if filters.query:
            pattern = _like_pattern(filters.query.strip())
            query = query.where(or_(
                CampusFind.dish_name.ilike(pattern, escape="\\"),
                CampusFind.restaurant_name.ilike(pattern, escape="\\"),
            ))
        total = self.db.scalar(select(func.count()).select_from(query.subquery())) or 0
        helpful_count = helpful_count_of(CampusFind.id).label("helpful_count")
        query = query.add_columns(helpful_count, voted_by(CampusFind.id, viewer_id).label("is_helpful_by_me"))
        # Newest first, then the id: the last two sort keys of every option, so ties come back in a fixed order.
        newest_first = [CampusFind.published_at.desc(), CampusFind.id.desc()]
        if filters.sort == "price_low_to_high":
            order = [CampusFind.item_price_paise.asc().nulls_last(), *newest_first]
        elif filters.sort == "rating_high_to_low":
            order = [CampusFind.rating.desc(), *newest_first]
        elif filters.sort == "most_helpful":
            order = [helpful_count.desc(), *newest_first]
        elif filters.sort == "trending":
            order = [recent_helpful_count_of(CampusFind.id, trending_since).desc(), *newest_first]
        else:
            order = newest_first
        rows = self.db.execute(query.order_by(*order).limit(filters.limit).offset(filters.offset)).all()
        return [(row[0], VoteSummary(row[1], bool(row[2]))) for row in rows], total

    # Returns this student's own reviews (optionally only one status), newest first, each with its vote numbers.
    def list_for_user(self, user_id: uuid.UUID, status: str | None) -> list[tuple[CampusFind, VoteSummary]]:
        query = select(
            CampusFind, helpful_count_of(CampusFind.id), voted_by(CampusFind.id, user_id)
        ).where(CampusFind.user_id == user_id)
        if status:
            query = query.where(CampusFind.status == status)
        rows = self.db.execute(query.order_by(CampusFind.created_at.desc(), CampusFind.id.desc())).all()
        return [(row[0], VoteSummary(row[1], bool(row[2]))) for row in rows]

    # Atomically reserves a verification run: succeeds only if the review is the student's, still pending,
    # and the cooldown has passed. Two requests at the same moment cannot both succeed.
    def claim_verification(self, find_id: uuid.UUID, user_id: uuid.UUID, now: datetime, cooldown_seconds: int) -> bool:
        statement = (
            update(CampusFind)
            .where(
                CampusFind.id == find_id,
                CampusFind.user_id == user_id,
                CampusFind.status == "pending",
                or_(
                    CampusFind.last_verification_at.is_(None),
                    CampusFind.last_verification_at <= now - timedelta(seconds=cooldown_seconds),
                ),
            )
            .values(last_verification_at=now)
            .returning(CampusFind.id)
            .execution_options(synchronize_session=False)
        )
        return self.db.execute(statement).first() is not None

    # Locks the student's review row for a short update (other writers wait until commit).
    def lock_owned(self, find_id: uuid.UUID, user_id: uuid.UUID) -> CampusFind | None:
        query = (
            select(CampusFind)
            .where(CampusFind.id == find_id, CampusFind.user_id == user_id)
            .with_for_update()
            .execution_options(populate_existing=True)
        )
        return self.db.scalar(query)

    # Deletes a Campus Find (with its stored purchase evidence).
    def delete(self, campus_find: CampusFind) -> None:
        self.db.delete(campus_find)
        self.db.flush()
