from typing import Protocol

from app.integrations.swiggy.order_models import ProviderOrderDetails, ProviderOrderSummary
from app.schemas.restaurant_schema import (
    MenuSearchResponse,
    RestaurantMenuResponse,
    RestaurantSearchResponse,
    SearchRestaurantsRequest,
)


# The three read-only things a food provider must do. The live and mock adapters both follow this.
class FoodDiscoveryAdapter(Protocol):
    # Finds restaurants matching a text query near a location.
    async def search_restaurants(self, request: SearchRestaurantsRequest) -> RestaurantSearchResponse: ...

    # Gets one page of a restaurant's menu.
    async def get_restaurant_menu(
        self, restaurant_id: str, latitude: float, longitude: float, page: int, page_size: int
    ) -> RestaurantMenuResponse: ...

    # Searches dishes across restaurants near a location.
    async def search_menu(
        self, request: SearchRestaurantsRequest, veg_only: bool | None
    ) -> MenuSearchResponse: ...


# What the order service needs from a provider: where the data comes from, plus two read-only calls.
class OrderHistoryAdapter(Protocol):
    data_source: str  # "swiggy_live" or "mock"

    # Lists the student's most recent orders (already cleaned of private fields).
    async def get_order_history(self, limit: int) -> list[ProviderOrderSummary]: ...

    # Gets one order's cleaned details.
    async def get_order_details(self, order_id: str) -> ProviderOrderDetails: ...

    # Gets several orders' cleaned details (one session, one call at a time), in the same order as asked.
    async def get_many_order_details(self, order_ids: list[str]) -> list[ProviderOrderDetails]: ...
