import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, status

from app.controllers import campus_drop_basket_controller, campus_drop_controller
from app.dependencies.auth import get_current_user
from app.dependencies.campus_drop import get_campus_drop_basket_service, get_campus_drop_service
from app.repositories.campus_drop_repository import DropFilters
from app.schemas.campus_drop_basket_schema import (
    BasketConfirmRequest,
    BasketReplaceRequest,
    BasketResponse,
    MenuItemCreate,
    MenuItemResponse,
    MenuListResponse,
)
from app.schemas.campus_drop_schema import (
    CampusDropActionResponse,
    CampusDropCancel,
    CampusDropCreate,
    CampusDropListResponse,
    CampusDropMineResponse,
    CampusDropResponse,
    DropStatus,
)
from app.services.campus_drop_basket_service import CampusDropBasketService
from app.services.campus_drop_service import CampusDropService

# Every Campus Drop route needs the NSUT Bites login.
router = APIRouter(prefix="/api/v1/campus-drops", tags=["campus-drops"], dependencies=[Depends(get_current_user)])


# GET /api/v1/campus-drops: drops of YOUR campus, soonest pickup first, with filters and paging. Read-only.
@router.get("", response_model=CampusDropListResponse)
def list_campus_drops(
    status_filter: Annotated[DropStatus | None, Query(alias="status")] = None,
    restaurant_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    pickup_point_id: uuid.UUID | None = None,
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
    service: CampusDropService = Depends(get_campus_drop_service),
) -> CampusDropListResponse:
    filters = DropFilters(status_filter, restaurant_id, pickup_point_id, limit, offset)
    return campus_drop_controller.list_drops(filters, service)


# POST /api/v1/campus-drops: operators create a drop on THEIR campus (201).
@router.post("", response_model=CampusDropActionResponse, status_code=status.HTTP_201_CREATED)
def create_campus_drop(
    request: CampusDropCreate, service: CampusDropService = Depends(get_campus_drop_service)
) -> CampusDropActionResponse:
    return campus_drop_controller.create(request, service)


# GET /api/v1/campus-drops/me: the drops YOU have joined (declared before "/{drop_id}").
@router.get("/me", response_model=CampusDropMineResponse)
def list_my_campus_drops(service: CampusDropService = Depends(get_campus_drop_service)) -> CampusDropMineResponse:
    return campus_drop_controller.list_mine(service)


# GET /api/v1/campus-drops/{id}: one drop of your campus (counts only; no participant details).
@router.get("/{drop_id}", response_model=CampusDropResponse)
def get_campus_drop(
    drop_id: uuid.UUID, service: CampusDropService = Depends(get_campus_drop_service)
) -> CampusDropResponse:
    return campus_drop_controller.get(drop_id, service)


# POST /api/v1/campus-drops/{id}/join: join before the cutoff if a place is free (safe to repeat).
@router.post("/{drop_id}/join", response_model=CampusDropActionResponse)
def join_campus_drop(
    drop_id: uuid.UUID, service: CampusDropService = Depends(get_campus_drop_service)
) -> CampusDropActionResponse:
    return campus_drop_controller.join(drop_id, service)


# POST /api/v1/campus-drops/{id}/leave: leave before the cutoff and free your place (safe to repeat).
@router.post("/{drop_id}/leave", response_model=CampusDropActionResponse)
def leave_campus_drop(
    drop_id: uuid.UUID, service: CampusDropService = Depends(get_campus_drop_service)
) -> CampusDropActionResponse:
    return campus_drop_controller.leave(drop_id, service)


# POST /api/v1/campus-drops/{id}/finalize: operators close booking after the cutoff (1+ joined -> locked,
# 0 -> closed_empty). Never cancels because of low demand. Safe to repeat.
@router.post("/{drop_id}/finalize", response_model=CampusDropActionResponse)
def finalize_campus_drop(
    drop_id: uuid.UUID, service: CampusDropService = Depends(get_campus_drop_service)
) -> CampusDropActionResponse:
    return campus_drop_controller.finalize(drop_id, service)


# POST /api/v1/campus-drops/{id}/cancel: operators cancel for an exceptional operational reason (required).
@router.post("/{drop_id}/cancel", response_model=CampusDropActionResponse)
def cancel_campus_drop(
    drop_id: uuid.UUID, request: CampusDropCancel, service: CampusDropService = Depends(get_campus_drop_service)
) -> CampusDropActionResponse:
    return campus_drop_controller.cancel(drop_id, request, service)


# ---------- simulated menu and baskets (Task 07). Nothing here orders from Swiggy or takes a payment. ----------


# GET /api/v1/campus-drops/{id}/menu: the drop's SIMULATED menu (prices in paise; not verified Swiggy prices).
@router.get("/{drop_id}/menu", response_model=MenuListResponse)
def list_campus_drop_menu(
    drop_id: uuid.UUID, service: CampusDropBasketService = Depends(get_campus_drop_basket_service)
) -> MenuListResponse:
    return campus_drop_basket_controller.list_menu(drop_id, service)


# POST /api/v1/campus-drops/{id}/menu: operators add a dish to the simulated menu of a drop on THEIR campus (201).
@router.post("/{drop_id}/menu", response_model=MenuItemResponse, status_code=status.HTTP_201_CREATED)
def add_campus_drop_menu_item(
    drop_id: uuid.UUID,
    request: MenuItemCreate,
    service: CampusDropBasketService = Depends(get_campus_drop_basket_service),
) -> MenuItemResponse:
    return campus_drop_basket_controller.add_menu_item(drop_id, request, service)


# GET /api/v1/campus-drops/{id}/basket: YOUR basket only, with a provisional or finalized estimate.
@router.get("/{drop_id}/basket", response_model=BasketResponse)
def get_my_basket(
    drop_id: uuid.UUID, service: CampusDropBasketService = Depends(get_campus_drop_basket_service)
) -> BasketResponse:
    return campus_drop_basket_controller.get_basket(drop_id, service)


# PUT /api/v1/campus-drops/{id}/basket: create or replace YOUR basket (dish ids + quantities only; prices
# come from the server). Before the cutoff, and only after joining.
@router.put("/{drop_id}/basket", response_model=BasketResponse)
def replace_my_basket(
    drop_id: uuid.UUID,
    request: BasketReplaceRequest,
    service: CampusDropBasketService = Depends(get_campus_drop_basket_service),
) -> BasketResponse:
    return campus_drop_basket_controller.replace_basket(drop_id, request, service)


# POST /api/v1/campus-drops/{id}/basket/confirm: agree to take part in the simulation ({"confirm_simulation": true}).
@router.post("/{drop_id}/basket/confirm", response_model=BasketResponse)
def confirm_my_basket(
    drop_id: uuid.UUID,
    request: BasketConfirmRequest,
    service: CampusDropBasketService = Depends(get_campus_drop_basket_service),
) -> BasketResponse:
    return campus_drop_basket_controller.confirm_basket(drop_id, request, service)


# DELETE /api/v1/campus-drops/{id}/basket: remove YOUR basket before the cutoff (safe to repeat).
@router.delete("/{drop_id}/basket", response_model=BasketResponse)
def delete_my_basket(
    drop_id: uuid.UUID, service: CampusDropBasketService = Depends(get_campus_drop_basket_service)
) -> BasketResponse:
    return campus_drop_basket_controller.delete_basket(drop_id, service)
