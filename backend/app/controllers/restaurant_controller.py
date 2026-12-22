import logging
from collections.abc import Awaitable
from typing import TypeVar

from fastapi import HTTPException, status

from app.exceptions.swiggy_exceptions import (
    SwiggyAuthRequiredError,
    SwiggyConnectionRequiredError,
    SwiggyError,
    SwiggyInvalidResponseError,
    SwiggyNoAddressError,
    SwiggyRateLimitError,
    SwiggyTimeoutError,
    SwiggyToolError,
    SwiggyUnavailableError,
)
from app.controllers.swiggy_rate_limit import swiggy_rate_limit_to_http
from app.schemas.restaurant_schema import (
    MenuSearchResponse,
    RestaurantMenuResponse,
    RestaurantSearchResponse,
    SearchRestaurantsRequest,
)
from app.services.restaurant_service import RestaurantService

T = TypeVar("T")

logger = logging.getLogger("uvicorn.error")


# Turns one Swiggy error into a short, safe HTTP error for the API client (no tokens or provider details).
def _to_http_error(error: SwiggyError) -> HTTPException:
    if isinstance(error, SwiggyConnectionRequiredError):
        return HTTPException(
            status.HTTP_403_FORBIDDEN,
            {
                "code": "SWIGGY_CONNECTION_REQUIRED",
                "message": "Connect your Swiggy account first: call POST /api/v1/swiggy/connect, "
                "finish the login in your browser, then try again.",
            },
        )
    if isinstance(error, SwiggyRateLimitError):  # checked early: never shown as a plain "unavailable"
        return swiggy_rate_limit_to_http(error)
    if isinstance(error, SwiggyAuthRequiredError):
        return HTTPException(
            status.HTTP_503_SERVICE_UNAVAILABLE,
            "Swiggy access is not authorized. Live mode needs a Swiggy OAuth token.",
        )
    if isinstance(error, SwiggyNoAddressError):
        return HTTPException(
            status.HTTP_409_CONFLICT,
            "Swiggy needs at least one saved delivery address to show a restaurant menu. "
            "Add one in the Swiggy app, then try again.",
        )
    if isinstance(error, SwiggyTimeoutError):
        return HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Swiggy did not respond in time")
    if isinstance(error, SwiggyUnavailableError):
        return HTTPException(status.HTTP_502_BAD_GATEWAY, "Swiggy is currently unavailable")
    if isinstance(error, SwiggyToolError):  # Swiggy answered, but refused or could not do this request
        return HTTPException(status.HTTP_502_BAD_GATEWAY, "Swiggy could not complete this request")
    if isinstance(error, SwiggyInvalidResponseError):  # Swiggy answered, but in a shape we cannot read
        return HTTPException(status.HTTP_502_BAD_GATEWAY, "Swiggy returned an unusable response")
    return HTTPException(status.HTTP_500_INTERNAL_SERVER_ERROR, "Food discovery failed")


# Runs a service call and turns Swiggy errors into short, safe HTTP errors.
# The error class and our own message go to the server log so a 502 can be diagnosed later. These
# messages never contain tokens or personal data: Swiggy's error text is shortened and token-like
# strings are hidden by the client, and shape errors list key names and types only.
async def _run(call: Awaitable[T]) -> T:
    try:
        return await call
    except SwiggyError as error:
        logger.warning("Swiggy discovery request failed: %s: %s", type(error).__name__, error)
        raise _to_http_error(error) from None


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
