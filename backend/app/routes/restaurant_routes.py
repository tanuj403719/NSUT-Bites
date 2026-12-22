from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.controllers import restaurant_controller
from app.dependencies.auth import get_current_user
from app.dependencies.restaurant import get_restaurant_service
from app.schemas.restaurant_schema import (
    MenuSearchResponse,
    RestaurantMenuResponse,
    RestaurantSearchResponse,
    SearchRestaurantsRequest,
)
from app.services.restaurant_service import RestaurantService

# Every route here needs a logged-in user (verified or not).
router = APIRouter(prefix="/api/v1", tags=["restaurants"], dependencies=[Depends(get_current_user)])


# GET /api/v1/restaurants/search: finds restaurants near the given coordinates.
@router.get("/restaurants/search", response_model=RestaurantSearchResponse)
async def search_restaurants(
    request: Annotated[SearchRestaurantsRequest, Query()],
    service: RestaurantService = Depends(get_restaurant_service),
) -> RestaurantSearchResponse:
    return await restaurant_controller.search_restaurants(request, service)


MENU_COORDINATE_NOTE = (
    "Checked for range and kept for API compatibility. Swiggy's live menu tool does not accept coordinates: "
    "it uses the student's saved Swiggy delivery address (their Swiggy default) instead."
)


# GET /api/v1/restaurants/{restaurant_id}/menu: one page of a restaurant's menu (paged by category).
# In live mode Swiggy looks the menu up for the student's saved Swiggy address, not these coordinates.
@router.get(
    "/restaurants/{restaurant_id}/menu",
    response_model=RestaurantMenuResponse,
    description="One page of a restaurant's menu, paged by category. In live mode Swiggy needs the student's "
    "saved Swiggy delivery address (their Swiggy default is used); 409 means no address is saved.",
)
async def get_restaurant_menu(
    restaurant_id: Annotated[str, Path(min_length=1, max_length=200)],
    latitude: Annotated[float, Query(ge=-90, le=90, description=MENU_COORDINATE_NOTE)],
    longitude: Annotated[float, Query(ge=-180, le=180, description=MENU_COORDINATE_NOTE)],
    page: Annotated[int, Query(ge=1)] = 1,
    page_size: Annotated[int, Query(ge=1, le=8)] = 5,
    service: RestaurantService = Depends(get_restaurant_service),
) -> RestaurantMenuResponse:
    return await restaurant_controller.get_restaurant_menu(
        restaurant_id, latitude, longitude, page, page_size, service
    )


# GET /api/v1/menu/search: finds dishes near the given coordinates (optional veg_only filter).
@router.get("/menu/search", response_model=MenuSearchResponse)
async def search_menu(
    request: Annotated[SearchRestaurantsRequest, Query()],
    veg_only: bool | None = None,
    service: RestaurantService = Depends(get_restaurant_service),
) -> MenuSearchResponse:
    return await restaurant_controller.search_menu(request, veg_only, service)
