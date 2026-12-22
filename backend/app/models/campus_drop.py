import uuid
from datetime import datetime

from sqlalchemy import (
    CheckConstraint,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Integer,
    String,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# Allowed values (also enforced by check constraints below).
DROP_STATUSES = ("open", "locked", "closed_empty", "cancelled")
RESTAURANT_SOURCES = ("demo", "operator_configured", "swiggy_live")
CAPACITY_CEILING = 100  # hard database limit; the configurable limit (CAMPUS_DROP_MAX_CAPACITY) is at most this
DEFAULT_DELIVERY_FEE_PAISE = 6000  # Rs 60: hypothetical group delivery cost used by the database default
MAX_DELIVERY_FEE_PAISE = 100_000  # Rs 1,000: sanity limit for this prototype


# A scheduled pickup slot for one restaurant at one campus pickup point.
# Students join it to show ORDERING INTENT before the booking cutoff. It is managed by NSUT Bites only:
# no Swiggy order, delivery partner or restaurant agreement is created by it (the delivery is simulated).
# target_participants is an efficiency goal, NOT a minimum: every non-empty drop may go ahead.
class CampusDrop(Base):
    __tablename__ = "campus_drops"

    __table_args__ = (
        # The pickup point must belong to the SAME campus as the drop (checked by the database).
        ForeignKeyConstraint(
            ["pickup_point_id", "campus_id"],
            ["campus_pickup_points.id", "campus_pickup_points.campus_id"],
            name="fk_campus_drops_pickup_point_same_campus",
            ondelete="RESTRICT",
        ),
        CheckConstraint("status IN ('open', 'locked', 'closed_empty', 'cancelled')", name="ck_campus_drops_status"),
        CheckConstraint(
            "restaurant_source IN ('demo', 'operator_configured', 'swiggy_live')",
            name="ck_campus_drops_restaurant_source",
        ),
        CheckConstraint("target_participants > 0", name="ck_campus_drops_target_positive"),
        CheckConstraint("capacity >= target_participants", name="ck_campus_drops_capacity_covers_target"),
        CheckConstraint(f"capacity <= {CAPACITY_CEILING}", name="ck_campus_drops_capacity_ceiling"),
        CheckConstraint("booking_cutoff < pickup_start", name="ck_campus_drops_cutoff_before_pickup"),
        CheckConstraint("pickup_start < pickup_end", name="ck_campus_drops_pickup_window"),
        CheckConstraint("char_length(btrim(title)) > 0", name="ck_campus_drops_title_not_blank"),
        # A cancelled drop always has a reason; other drops never have one.
        CheckConstraint(
            "(status = 'cancelled') = (cancellation_reason IS NOT NULL)",
            name="ck_campus_drops_cancellation_reason",
        ),
        CheckConstraint("status <> 'locked' OR locked_at IS NOT NULL", name="ck_campus_drops_locked_at"),
        CheckConstraint(
            f"estimated_delivery_fee_paise BETWEEN 0 AND {MAX_DELIVERY_FEE_PAISE}",
            name="ck_campus_drops_delivery_fee_range",
        ),
        CheckConstraint(
            "finalized_basket_count IS NULL OR finalized_basket_count >= 0",
            name="ck_campus_drops_finalized_basket_count",
        ),
        # Only one ACTIVE (open or locked) drop for the same restaurant, pickup point and pickup window.
        Index(
            "uq_campus_drops_active_slot",
            "restaurant_id", "pickup_point_id", "pickup_start", "pickup_end",
            unique=True,
            postgresql_where=text("status IN ('open', 'locked')"),
        ),
        # Campus listing, ordered by pickup time (optionally filtered by status).
        Index("ix_campus_drops_campus_pickup", "campus_id", "pickup_start", "id"),
        Index("ix_campus_drops_campus_status", "campus_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    campus_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campuses.id", ondelete="RESTRICT"))
    pickup_point_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), index=True)

    restaurant_id: Mapped[str] = mapped_column(String(100))
    restaurant_name: Mapped[str] = mapped_column(String(200))
    # Set by the backend, never by the client. "swiggy_live" only after a verified Swiggy lookup.
    restaurant_source: Mapped[str] = mapped_column(String(30))
    title: Mapped[str] = mapped_column(String(120))

    # All stored in UTC (timestamptz). Shown to students in the campus time zone (Asia/Kolkata).
    booking_cutoff: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    pickup_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    pickup_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    target_participants: Mapped[int] = mapped_column(Integer)
    capacity: Mapped[int] = mapped_column(Integer)

    status: Mapped[str] = mapped_column(String(20), default="open", server_default="open")
    cancellation_reason: Mapped[str | None] = mapped_column(String(300))

    # SET NULL: if the operator's account is deleted, the drop (and its students' participation) stays.
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    locked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    # Hypothetical consolidated delivery cost for the whole group, in paise. A SIMULATION estimate only:
    # not a Swiggy quote, not an actual delivery charge. Existing drops get the default (Rs 60).
    estimated_delivery_fee_paise: Mapped[int] = mapped_column(
        Integer, default=DEFAULT_DELIVERY_FEE_PAISE, server_default=str(DEFAULT_DELIVERY_FEE_PAISE)
    )
    # How many confirmed baskets received a simulated bill at finalization (NULL until finalized).
    finalized_basket_count: Mapped[int | None] = mapped_column(Integer)
