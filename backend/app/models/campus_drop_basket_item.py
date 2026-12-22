import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

MAX_QUANTITY_PER_ITEM = 10


# One dish line in a student's simulated basket. The name and unit price are SNAPSHOTS copied from the
# drop's menu by the backend when the line is saved, so later menu changes never change this line.
class CampusDropBasketItem(Base):
    __tablename__ = "campus_drop_basket_items"

    __table_args__ = (
        # The same dish appears at most once per basket (change its quantity instead).
        UniqueConstraint("basket_id", "menu_item_id", name="uq_campus_drop_basket_items_basket_menu_item"),
        CheckConstraint(
            f"quantity BETWEEN 1 AND {MAX_QUANTITY_PER_ITEM}", name="ck_campus_drop_basket_items_quantity"
        ),
        CheckConstraint("unit_price_paise >= 0", name="ck_campus_drop_basket_items_price_not_negative"),
        CheckConstraint(
            "line_total_paise = quantity * unit_price_paise", name="ck_campus_drop_basket_items_line_total"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # CASCADE: deleting a basket removes its lines.
    basket_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campus_drop_baskets.id", ondelete="CASCADE"), index=True
    )
    # No ON DELETE action: a dish that is in someone's basket cannot be deleted on its own
    # (deleting the whole drop still removes everything together).
    menu_item_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campus_drop_menu_items.id"), index=True)
    item_name: Mapped[str] = mapped_column(String(120))
    quantity: Mapped[int] = mapped_column(Integer)
    unit_price_paise: Mapped[int] = mapped_column(Integer)
    line_total_paise: Mapped[int] = mapped_column(Integer)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
