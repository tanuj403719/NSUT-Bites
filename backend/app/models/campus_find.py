import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    SmallInteger,
    String,
    false,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

REQUIRED_PURCHASE_COUNT = 3  # Repeat-3 rule; set by the backend only
LIVE_DATA_SOURCE = "swiggy_live"
MOCK_DATA_SOURCE = "mock"


# A student's review of one dish from one restaurant, shared with their campus.
# It stays "pending" (visible only to the author) until the same dish is found in at least three
# separate delivered Swiggy orders; then it becomes "published" in the campus feed.
# Raw Swiggy order ids are never stored: only an HMAC fingerprint of the original purchase.
class CampusFind(Base):
    __tablename__ = "campus_finds"

    __table_args__ = (
        CheckConstraint("rating BETWEEN 1 AND 5", name="ck_campus_finds_rating"),
        CheckConstraint("char_length(review) BETWEEN 1 AND 500", name="ck_campus_finds_review_length"),
        CheckConstraint("status IN ('pending', 'published')", name="ck_campus_finds_status"),
        CheckConstraint("data_source IN ('swiggy_live', 'mock')", name="ck_campus_finds_data_source"),
        CheckConstraint(
            "verification_method IS NULL OR verification_method IN ('item_id', 'normalized_name')",
            name="ck_campus_finds_verification_method",
        ),
        CheckConstraint("quantity IS NULL OR quantity > 0", name="ck_campus_finds_quantity"),
        CheckConstraint("verified_purchase_count >= 0", name="ck_campus_finds_count_non_negative"),
        CheckConstraint("required_purchase_count >= 3", name="ck_campus_finds_required_count"),
        CheckConstraint(
            "(order_total_paise IS NULL OR order_total_paise >= 0)"
            " AND (item_price_paise IS NULL OR item_price_paise >= 0)"
            " AND (discount_paise IS NULL OR discount_paise >= 0)",
            name="ck_campus_finds_money_non_negative",
        ),
        CheckConstraint(
            "NOT repeat_purchase_verified OR verified_purchase_count >= required_purchase_count",
            name="ck_campus_finds_repeat_needs_count",
        ),
        # The key rule: nothing can be published unless the Repeat-3 requirement is really met.
        CheckConstraint(
            "status <> 'published' OR ("
            "repeat_purchase_verified AND verified_purchase"
            " AND verified_purchase_count >= required_purchase_count"
            " AND data_source = 'swiggy_live'"
            " AND order_total_paise IS NOT NULL"
            " AND published_at IS NOT NULL)",
            name="ck_campus_finds_published_requires_verification",
        ),
        # One review per student for the same dish (by exact normalized name) from the same restaurant...
        Index(
            "uq_campus_finds_user_restaurant_dish_name",
            "user_id", "restaurant_id", "normalized_dish_name",
            unique=True,
        ),
        # ...and also by Swiggy item id when known, so a renamed dish cannot slip in as a duplicate.
        Index(
            "uq_campus_finds_user_restaurant_item",
            "user_id", "restaurant_id", "item_id",
            unique=True,
            postgresql_where=text("item_id IS NOT NULL"),
        ),
        # Campus feed: published posts of one campus, newest first (also used for deterministic paging).
        Index(
            "ix_campus_finds_feed_latest",
            "campus_id", "published_at", "id",
            postgresql_where=text("status = 'published'"),
        ),
        # Campus feed filtered or sorted by historical dish price.
        Index(
            "ix_campus_finds_feed_price",
            "campus_id", "item_price_paise",
            postgresql_where=text("status = 'published'"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # CASCADE: deleting a user deletes their reviews and the stored purchase evidence with them.
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    campus_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campuses.id", ondelete="RESTRICT"), index=True)
    # HMAC-SHA256(secret, user id + Swiggy order id). Internal only; never returned by the API.
    purchase_fingerprint: Mapped[str] = mapped_column(String(64))

    restaurant_id: Mapped[str] = mapped_column(String(100))
    restaurant_name: Mapped[str | None] = mapped_column(String(200))
    item_id: Mapped[str | None] = mapped_column(String(100))
    dish_name: Mapped[str] = mapped_column(String(200))
    normalized_dish_name: Mapped[str] = mapped_column(String(200))
    quantity: Mapped[int | None] = mapped_column(SmallInteger)
    # Only the selected dish's safe display fields (name, quantity, veg). Never the raw Swiggy answer.
    items: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list, server_default=text("'[]'::jsonb"))

    # Historical amounts in paise, stored only when Swiggy labelled them as rupees. Not current offers.
    order_total_paise: Mapped[int | None] = mapped_column(Integer)
    item_price_paise: Mapped[int | None] = mapped_column(Integer)
    discount_paise: Mapped[int | None] = mapped_column(Integer)

    rating: Mapped[int] = mapped_column(SmallInteger)
    review: Mapped[str] = mapped_column(String(500))

    status: Mapped[str] = mapped_column(String(20), default="pending", server_default="pending")
    verified_purchase: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    verified_purchase_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    required_purchase_count: Mapped[int] = mapped_column(
        Integer, default=REQUIRED_PURCHASE_COUNT, server_default=str(REQUIRED_PURCHASE_COUNT)
    )
    repeat_purchase_verified: Mapped[bool] = mapped_column(Boolean, default=False, server_default=false())
    verification_method: Mapped[str | None] = mapped_column(String(30))
    verification_reason: Mapped[str | None] = mapped_column(String(60))
    data_source: Mapped[str] = mapped_column(String(20))

    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_verification_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
