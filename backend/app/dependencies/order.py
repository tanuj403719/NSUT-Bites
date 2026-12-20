from fastapi import Depends

from app.core.config import settings
from app.dependencies.auth import get_current_user
from app.integrations.swiggy.adapter import SwiggyFoodAdapter
from app.integrations.swiggy.connection_manager import connection_manager
from app.integrations.swiggy.mock_adapter import MockSwiggyAdapter
from app.models.user import User
from app.services.swiggy_order_service import SwiggyOrderService
from app.services.swiggy_service import SwiggyService


# Builds the order service for the logged-in student, using exactly the configured mode (never falls back).
def get_order_service(current_user: User = Depends(get_current_user)) -> SwiggyOrderService:
    user_id = current_user.id
    if settings.SWIGGY_MCP_MODE == "mock":
        return SwiggyOrderService(MockSwiggyAdapter(), user_id, lambda _user_id: None)

    swiggy_service = SwiggyService()

    # Opens an MCP client with this student's own Swiggy login (raises if they are not connected).
    def open_client():
        return swiggy_service.authorized_client(user_id)

    return SwiggyOrderService(SwiggyFoodAdapter(open_client), user_id, connection_manager.get_connection_id)
