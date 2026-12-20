from typing import Annotated

from fastapi import APIRouter, Depends, Path, Query

from app.controllers import swiggy_order_controller
from app.dependencies.auth import get_current_user
from app.dependencies.order import get_order_service
from app.schemas.swiggy_order_schema import OrderDetailsResponse, OrderHistoryResponse
from app.services.swiggy_order_service import SwiggyOrderService

# Private to the logged-in student: every route needs the NSUT Bites login.
router = APIRouter(prefix="/api/v1/swiggy", tags=["swiggy-orders"], dependencies=[Depends(get_current_user)])


# GET /api/v1/swiggy/orders: your recent Swiggy orders (default 5, Swiggy's maximum is 15).
@router.get("/orders", response_model=OrderHistoryResponse)
async def get_my_orders(
    limit: Annotated[int, Query(ge=1, le=15)] = 5,
    service: SwiggyOrderService = Depends(get_order_service),
) -> OrderHistoryResponse:
    return await swiggy_order_controller.get_my_orders(limit, service)


# GET /api/v1/swiggy/orders/{order_ref}: safe details of one of YOUR orders (use a reference from the list).
@router.get("/orders/{order_ref}", response_model=OrderDetailsResponse)
async def get_my_order_details(
    order_ref: Annotated[str, Path(min_length=1, max_length=100)],
    service: SwiggyOrderService = Depends(get_order_service),
) -> OrderDetailsResponse:
    return await swiggy_order_controller.get_my_order_details(order_ref, service)
