import uuid
from collections.abc import Callable

from fastapi import Depends

from app.core.config import settings
from app.dependencies.auth import get_current_user
from app.integrations.swiggy.adapter import SwiggyFoodAdapter
from app.integrations.swiggy.base import OrderHistoryAdapter
from app.integrations.swiggy.connection_manager import connection_manager
from app.integrations.swiggy.mock_adapter import MockSwiggyAdapter
from app.models.user import User
from app.services.swiggy_order_service import SwiggyOrderService
from app.services.swiggy_service import SwiggyService


# Picks the order adapter for one student using exactly the configured mode (never falls back), plus the
# function that finds their current Swiggy connection id. Shared by the order APIs and Campus Finds.
def build_order_adapter(user_id: uuid.UUID) -> tuple[OrderHistoryAdapter, Callable[[uuid.UUID], uuid.UUID | None]]:
    if settings.SWIGGY_MCP_MODE == "mock":
        return MockSwiggyAdapter(), lambda _user_id: None

    swiggy_service = SwiggyService()

    # Opens an MCP client with this student's own Swiggy login (raises if they are not connected).
    def open_client():
        return swiggy_service.authorized_client(user_id)

    return SwiggyFoodAdapter(open_client), connection_manager.get_connection_id


# Builds the order service for the logged-in student.
def get_order_service(current_user: User = Depends(get_current_user)) -> SwiggyOrderService:
    adapter, connection_lookup = build_order_adapter(current_user.id)
    return SwiggyOrderService(adapter, current_user.id, connection_lookup)
