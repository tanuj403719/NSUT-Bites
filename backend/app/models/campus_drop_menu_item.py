import uuid
from datetime import datetime

from sqlalchemy import Boolean, CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func, true
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# Where a menu item came from (also enforced by a check constraint):
# - "demo": fictional item added by the demo seed script;
# - "operator_simulated": typed in by a campus operator for the simulation. NOT a verified Swiggy price.
# Live Swiggy menu items are NOT copied here: Swiggy's menu price has no documented unit (rupees or paise).
MENU_DATA_SOURCES = ("demo", "operator_simulated")
MAX_MENU_PRICE_PAISE = 1_000_000  # Rs 10,000 per unit: a sanity limit for this prototype


# One dish on the SIMULATED menu of one Campus Drop. Every item belongs to exactly one drop, and a drop has
# exactly one restaurant, so a drop's menu can never mix restaurants. Prices are integer paise with a known unit.
class CampusDropMenuItem(Base):
    __tablename__ = "campus_drop_menu_items"

    __table_args__ = (
        CheckConstraint("price_paise >= 0", name="ck_campus_drop_menu_items_price_not_negative"),
        CheckConstraint(f"price_paise <= {MAX_MENU_PRICE_PAISE}", name="ck_campus_drop_menu_items_price_ceiling"),
        CheckConstraint("char_length(btrim(name)) > 0", name="ck_campus_drop_menu_items_name_not_blank"),
        CheckConstraint(
            "data_source IN ('demo', 'operator_simulated')", name="ck_campus_drop_menu_items_data_source"
        ),
        # The menu of one drop, in the order it was created.
        Index("ix_campus_drop_menu_items_drop_created", "campus_drop_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # CASCADE: deleting a drop removes its simulated menu.
    campus_drop_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campus_drops.id", ondelete="CASCADE"))
    # Optional Swiggy dish id the operator looked at, kept only as an UNVERIFIED reference.
    provider_item_id: Mapped[str | None] = mapped_column(String(100))
    name: Mapped[str] = mapped_column(String(120))
    description: Mapped[str | None] = mapped_column(String(300))
    price_paise: Mapped[int] = mapped_column(Integer)
    is_veg: Mapped[bool | None] = mapped_column(Boolean)
    is_available: Mapped[bool] = mapped_column(Boolean, default=True, server_default=true())
    # Set by the backend, never by the client.
    data_source: Mapped[str] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
