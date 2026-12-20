from fastapi import Depends

from app.core.config import settings
from app.dependencies.auth import get_current_user
from app.integrations.swiggy.adapter import SwiggyFoodAdapter
from app.integrations.swiggy.mock_adapter import MockSwiggyAdapter
from app.models.user import User
from app.services.restaurant_service import RestaurantService
from app.services.swiggy_service import SwiggyService


# Builds the restaurant service using exactly the mode set in SWIGGY_MCP_MODE (never falls back).
# In live mode every query uses the logged-in student's OWN Swiggy connection; there is no global token.
def get_restaurant_service(current_user: User = Depends(get_current_user)) -> RestaurantService:
    if settings.SWIGGY_MCP_MODE == "mock":
        return RestaurantService(MockSwiggyAdapter())

    swiggy_service = SwiggyService()
    user_id = current_user.id

    # Opens an MCP client for this student, or raises SwiggyConnectionRequiredError if not connected.
    def open_client():
        return swiggy_service.authorized_client(user_id)

    return RestaurantService(SwiggyFoodAdapter(open_client))
