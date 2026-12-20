from collections.abc import Awaitable
from typing import TypeVar

from fastapi import HTTPException, status

from app.exceptions.swiggy_exceptions import (
    SwiggyAuthRequiredError,
    SwiggyConnectionRequiredError,
    SwiggyError,
    SwiggyInvalidResponseError,
    SwiggyTimeoutError,
    SwiggyToolError,
    SwiggyToolNotAllowedError,
    SwiggyUnavailableError,
)
from app.schemas.restaurant_schema import (
    MenuSearchResponse,
    RestaurantMenuResponse,
    RestaurantSearchResponse,
    SearchRestaurantsRequest,
)
from app.services.restaurant_service import RestaurantService

T = TypeVar("T")


# Runs a service call and turns Swiggy errors into short, safe HTTP errors.
async def _run(call: Awaitable[T]) -> T:
    try:
        return await call
    except SwiggyConnectionRequiredError:
        raise HTTPException(
            status.HTTP_403_FORBIDDEN,
            {
                "code": "SWIGGY_CONNECTION_REQUIRED",
                "message": "Connect your Swiggy account first: call POST /api/v1/swiggy/connect, "
                "finish the login in your browser, then try again.",
            },
        )
    except SwiggyAuthRequiredError:
        raise HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Swiggy access is not authorized. Live mode needs a Swiggy OAuth token.",
        )
    except SwiggyTimeoutError:
        raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Swiggy did not respond in time")
    except SwiggyUnavailableError:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Swiggy is currently unavailable")
    except (SwiggyInvalidResponseError, SwiggyToolError):
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Swiggy returned an unusable response")
    except (SwiggyToolNotAllowedError, SwiggyError):
        raise HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Food discovery failed")


# Restaurant discovery: searches restaurants by text and location.
async def search_restaurants(
    request: SearchRestaurantsRequest, service: RestaurantService
) -> RestaurantSearchResponse:
    return await _run(service.search_restaurants(request))


# Menu discovery: gets one page of a restaurant's menu.
async def get_restaurant_menu(
    restaurant_id: str,
    latitude: float,
    longitude: float,
    page: int,
    page_size: int,
    service: RestaurantService,
) -> RestaurantMenuResponse:
    return await _run(service.get_restaurant_menu(restaurant_id, latitude, longitude, page, page_size))


# Dish search: finds dishes by text and location.
async def search_menu(
    request: SearchRestaurantsRequest, veg_only: bool | None, service: RestaurantService
) -> MenuSearchResponse:
    return await _run(service.search_menu(request, veg_only))
