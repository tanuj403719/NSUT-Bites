import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

BASKET_STATUSES = ("draft", "confirmed", "finalized")


# One student's SIMULATED food basket in one Campus Drop. It is not a Swiggy cart and not an order.
# - draft: being edited (never billed);
# - confirmed: the student explicitly agreed to take part in the simulation (counts in the delivery split);
# - finalized: frozen when the drop was finalized, with its simulated delivery share and total.
# One basket per participation row, and a participation row is one student in one drop, so every student
# has at most one basket per drop.
class CampusDropBasket(Base):
    __tablename__ = "campus_drop_baskets"

    __table_args__ = (
        CheckConstraint("status IN ('draft', 'confirmed', 'finalized')", name="ck_campus_drop_baskets_status"),
        CheckConstraint("food_subtotal_paise >= 0", name="ck_campus_drop_baskets_subtotal_not_negative"),
        # Only draft baskets have no confirmation time.
        CheckConstraint("(status = 'draft') = (confirmed_at IS NULL)", name="ck_campus_drop_baskets_confirmed_at"),
        # Finalized baskets (and only they) have a finalization time, a delivery share and a total.
        CheckConstraint(
            "(status = 'finalized') = (finalized_at IS NOT NULL)", name="ck_campus_drop_baskets_finalized_at"
        ),
        CheckConstraint(
            "(status = 'finalized') = (delivery_share_paise IS NOT NULL)",
            name="ck_campus_drop_baskets_finalized_share",
        ),
        CheckConstraint(
            "(status = 'finalized') = (estimated_total_paise IS NOT NULL)",
            name="ck_campus_drop_baskets_finalized_total",
        ),
        CheckConstraint(
            "delivery_share_paise IS NULL OR delivery_share_paise >= 0", name="ck_campus_drop_baskets_share_not_negative"
        ),
        # The saved total always equals food + delivery share.
        CheckConstraint(
            "estimated_total_paise IS NULL OR estimated_total_paise = food_subtotal_paise + delivery_share_paise",
            name="ck_campus_drop_baskets_total_matches",
        ),
        Index("ix_campus_drop_baskets_status", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # unique=True: at most one basket per participant (student + drop). CASCADE: removed with the participation.
    participant_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campus_drop_participants.id", ondelete="CASCADE"), unique=True
    )
    status: Mapped[str] = mapped_column(String(10), default="draft", server_default="draft")
    # Always calculated by the backend from the price snapshots, never sent by the client.
    food_subtotal_paise: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    delivery_share_paise: Mapped[int | None] = mapped_column(Integer)
    estimated_total_paise: Mapped[int | None] = mapped_column(Integer)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    finalized_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
