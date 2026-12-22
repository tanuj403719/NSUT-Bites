import logging

from fastapi import HTTPException, status

from app.exceptions.swiggy_exceptions import (
    SwiggyAuthRequiredError,
    SwiggyConnectionRequiredError,
    SwiggyError,
    SwiggyNoAddressError,
    SwiggyOrderReferenceError,
    SwiggyRateLimitError,
    SwiggyTimeoutError,
)
from app.controllers.swiggy_rate_limit import swiggy_rate_limit_to_http
from app.schemas.swiggy_order_schema import OrderDetailsResponse, OrderHistoryResponse
from app.services.swiggy_order_service import SwiggyOrderService


logger = logging.getLogger("uvicorn.error")


# Turns order-related errors into short, safe HTTP errors (never includes order or personal data).
# The error class and our own message are logged for developers; they contain no order values.
def swiggy_error_to_http(error: SwiggyError) -> HTTPException:
    logger.warning("Swiggy order request failed: %s: %s", type(error).__name__, error)
    if isinstance(error, SwiggyConnectionRequiredError):
        return HTTPException(
            status.HTTP_403_FORBIDDEN,
            {
                "code": "SWIGGY_CONNECTION_REQUIRED",
                "message": "Connect your Swiggy account first: call POST /api/v1/swiggy/connect, "
                "finish the login in your browser, then try again.",
            },
        )
    if isinstance(error, SwiggyRateLimitError):
        return swiggy_rate_limit_to_http(error)
    if isinstance(error, SwiggyOrderReferenceError):
        return HTTPException(
            status.HTTP_404_NOT_FOUND,
            "Unknown or expired order reference. Call GET /api/v1/swiggy/orders again to get fresh references.",
        )
    if isinstance(error, SwiggyNoAddressError):
        return HTTPException(
            status.HTTP_409_CONFLICT,
            "Swiggy needs at least one saved delivery address to look up order history. Add one in the Swiggy app.",
        )
    if isinstance(error, SwiggyTimeoutError):
        return HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Swiggy did not respond in time")
    if isinstance(error, SwiggyAuthRequiredError):
        return HTTPException(status.HTTP_503_SERVICE_UNAVAILABLE, "Swiggy access is not authorized")
    return HTTPException(status.HTTP_502_BAD_GATEWAY, "Swiggy returned an unusable response")


# Returns the student's recent orders.
async def get_my_orders(limit: int, service: SwiggyOrderService) -> OrderHistoryResponse:
    try:
        return await service.get_my_orders(limit)
    except SwiggyError as error:
        raise swiggy_error_to_http(error)


# Returns safe details of one of the student's own orders.
async def get_my_order_details(order_ref: str, service: SwiggyOrderService) -> OrderDetailsResponse:
    try:
        return await service.get_my_order_details(order_ref)
    except SwiggyError as error:
        raise swiggy_error_to_http(error)
