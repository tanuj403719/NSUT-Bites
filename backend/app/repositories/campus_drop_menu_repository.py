import uuid

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.campus_drop_menu_item import CampusDropMenuItem


# Database queries for the campus_drop_menu_items table. No business rules live here.
class CampusDropMenuRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Adds a menu item and flushes it so the database checks its constraints (the caller commits).
    def add(self, item: CampusDropMenuItem) -> CampusDropMenuItem:
        self.db.add(item)
        self.db.flush()
        return item

    # Returns the menu of one drop in creation order (then by name) (optionally only the available dishes).
    def list_for_drop(self, drop_id: uuid.UUID, available_only: bool) -> list[CampusDropMenuItem]:
        query = select(CampusDropMenuItem).where(CampusDropMenuItem.campus_drop_id == drop_id)
        if available_only:
            query = query.where(CampusDropMenuItem.is_available.is_(True))
        query = query.order_by(CampusDropMenuItem.created_at, CampusDropMenuItem.name, CampusDropMenuItem.id)
        return list(self.db.scalars(query.execution_options(populate_existing=True)))

    # Returns the requested dishes that belong to THIS drop, by id. Ids of other drops are simply missing.
    def get_many_for_drop(
        self, drop_id: uuid.UUID, menu_item_ids: list[uuid.UUID]
    ) -> dict[uuid.UUID, CampusDropMenuItem]:
        if not menu_item_ids:
            return {}
        query = select(CampusDropMenuItem).where(
            CampusDropMenuItem.campus_drop_id == drop_id, CampusDropMenuItem.id.in_(menu_item_ids)
        )
        return {item.id: item for item in self.db.scalars(query.execution_options(populate_existing=True))}
