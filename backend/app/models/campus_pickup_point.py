import uuid
from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Numeric, String, UniqueConstraint, func, true
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


# A place on campus where students collect a Campus Drop (for example "Main Gate Pickup").
# It is a location configured inside NSUT Bites by an operator; it is not approved or known by Swiggy.
class CampusPickupPoint(Base):
    __tablename__ = "campus_pickup_points"

    __table_args__ = (
        CheckConstraint("latitude BETWEEN -90 AND 90", name="ck_campus_pickup_points_latitude"),
        CheckConstraint("longitude BETWEEN -180 AND 180", name="ck_campus_pickup_points_longitude"),
        CheckConstraint("char_length(btrim(name)) > 0", name="ck_campus_pickup_points_name_not_blank"),
        # No two pickup points with the same normalized name in one campus ("Main Gate" = " main  GATE ").
        UniqueConstraint("campus_id", "normalized_name", name="uq_campus_pickup_points_campus_name"),
        # Lets campus_drops point at (pickup point, campus) together, so the database itself
        # refuses a drop whose pickup point belongs to a different campus.
        UniqueConstraint("id", "campus_id", name="uq_campus_pickup_points_id_campus"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # RESTRICT: a campus with pickup points cannot be deleted by accident.
    campus_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campuses.id", ondelete="RESTRICT"), index=True)
    name: Mapped[str] = mapped_column(String(100))
    normalized_name: Mapped[str] = mapped_column(String(100))
    description: Mapped[str | None] = mapped_column(String(300))
    # Degrees with 6 decimals (about 10 cm), stored exactly.
    latitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal] = mapped_column(Numeric(9, 6))
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
