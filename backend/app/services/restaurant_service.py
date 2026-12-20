from collections.abc import Awaitable
from typing import TypeVar

from pydantic import ValidationError

from app.exceptions.swiggy_exceptions import SwiggyInvalidResponseError
from app.integrations.swiggy.base import FoodDiscoveryAdapter
from app.schemas.restaurant_schema import (
    MenuSearchResponse,
    RestaurantMenuResponse,
    RestaurantSearchResponse,
    SearchRestaurantsRequest,
)

T = TypeVar("T")


# Business logic for read-only food discovery. It only uses the adapter it was given (live or mock).
class RestaurantService:
    # Stores the adapter chosen by configuration.
    def __init__(self, adapter: FoodDiscoveryAdapter) -> None:
        self._adapter = adapter

    # Waits for an adapter call; a badly shaped provider answer becomes our "invalid response" error.
    @staticmethod
    async def _guard(call: Awaitable[T]) -> T:
        try:
            return await call
        except ValidationError:
            raise SwiggyInvalidResponseError("Provider returned data in an unexpected format") from None

    # Searches restaurants near the given location.
    async def search_restaurants(self, request: SearchRestaurantsRequest) -> RestaurantSearchResponse:
        return await self._guard(self._adapter.search_restaurants(request))

    # Gets one page of a restaurant's menu.
    async def get_restaurant_menu(
        self, restaurant_id: str, latitude: float, longitude: float, page: int, page_size: int
    ) -> RestaurantMenuResponse:
        return await self._guard(
            self._adapter.get_restaurant_menu(restaurant_id, latitude, longitude, page, page_size)
        )

    # Searches dishes near the given location.
    async def search_menu(
        self, request: SearchRestaurantsRequest, veg_only: bool | None
    ) -> MenuSearchResponse:
        return await self._guard(self._adapter.search_menu(request, veg_only))
