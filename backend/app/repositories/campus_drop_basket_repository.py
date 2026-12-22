import uuid

from sqlalchemy import delete, exists, func, select
from sqlalchemy.orm import Session

from app.models.campus_drop_basket import CampusDropBasket
from app.models.campus_drop_basket_item import CampusDropBasketItem
from app.models.campus_drop_participant import CampusDropParticipant


# SQL for "this basket has at least one line". Used inside bigger queries.
def _has_items():
    return exists().where(CampusDropBasketItem.basket_id == CampusDropBasket.id)


# Database queries for campus_drop_baskets and campus_drop_basket_items. No business rules live here.
class CampusDropBasketRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Returns the basket of one participation row (one student in one drop), or None. Always fresh values.
    def get_for_participant(self, participant_id: uuid.UUID) -> CampusDropBasket | None:
        query = select(CampusDropBasket).where(CampusDropBasket.participant_id == participant_id)
        return self.db.scalar(query.execution_options(populate_existing=True))

    # Adds a new (empty, draft) basket and flushes it (the caller commits).
    def add(self, basket: CampusDropBasket) -> CampusDropBasket:
        self.db.add(basket)
        self.db.flush()
        return basket

    # Returns the lines of one basket in the order they were saved.
    def items_of(self, basket_id: uuid.UUID) -> list[CampusDropBasketItem]:
        query = (
            select(CampusDropBasketItem)
            .where(CampusDropBasketItem.basket_id == basket_id)
            .order_by(CampusDropBasketItem.created_at, CampusDropBasketItem.item_name, CampusDropBasketItem.id)
        )
        return list(self.db.scalars(query.execution_options(populate_existing=True)))

    # Replaces all lines of a basket with the given ones and flushes (the caller commits).
    def replace_items(self, basket_id: uuid.UUID, items: list[CampusDropBasketItem]) -> None:
        self.db.execute(delete(CampusDropBasketItem).where(CampusDropBasketItem.basket_id == basket_id))
        self.db.add_all(items)
        self.db.flush()

    # Deletes one basket (its lines go with it) and flushes (the caller commits).
    def delete(self, basket: CampusDropBasket) -> None:
        self.db.delete(basket)
        self.db.flush()

    # Returns the baskets that count in the delivery split of one drop, in the agreed order
    # (earliest confirmation first, then id): status "confirmed", owner still "joined", at least one line.
    def eligible_for_drop(self, drop_id: uuid.UUID) -> list[CampusDropBasket]:
        query = (
            select(CampusDropBasket)
            .join(CampusDropParticipant, CampusDropParticipant.id == CampusDropBasket.participant_id)
            .where(
                CampusDropParticipant.campus_drop_id == drop_id,
                CampusDropParticipant.status == "joined",
                CampusDropBasket.status == "confirmed",
                _has_items(),
            )
            .order_by(CampusDropBasket.confirmed_at, CampusDropBasket.id)
        )
        return list(self.db.scalars(query.execution_options(populate_existing=True)))

    # Returns the sum of the line totals of each given basket (baskets without lines are left out).
    def subtotals_of(self, basket_ids: list[uuid.UUID]) -> dict[uuid.UUID, int]:
        if not basket_ids:
            return {}
        query = (
            select(CampusDropBasketItem.basket_id, func.sum(CampusDropBasketItem.line_total_paise))
            .where(CampusDropBasketItem.basket_id.in_(basket_ids))
            .group_by(CampusDropBasketItem.basket_id)
        )
        return {basket_id: int(total) for basket_id, total in self.db.execute(query)}
