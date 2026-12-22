import uuid

from app.controllers.campus_drop_controller import run
from app.schemas.campus_drop_basket_schema import (
    BasketConfirmRequest,
    BasketReplaceRequest,
    BasketResponse,
    MenuItemCreate,
    MenuItemResponse,
    MenuListResponse,
)
from app.services.campus_drop_basket_service import CampusDropBasketService


# Returns a drop's simulated menu.
def list_menu(drop_id: uuid.UUID, service: CampusDropBasketService) -> MenuListResponse:
    return run(lambda: service.list_menu(drop_id))


# Adds a dish to a drop's simulated menu (operators only).
def add_menu_item(drop_id: uuid.UUID, request: MenuItemCreate, service: CampusDropBasketService) -> MenuItemResponse:
    return run(lambda: service.add_menu_item(drop_id, request))


# Returns the logged-in student's own basket.
def get_basket(drop_id: uuid.UUID, service: CampusDropBasketService) -> BasketResponse:
    return run(lambda: service.get_basket(drop_id))


# Creates or replaces the logged-in student's basket.
def replace_basket(drop_id: uuid.UUID, request: BasketReplaceRequest, service: CampusDropBasketService) -> BasketResponse:
    return run(lambda: service.replace_basket(drop_id, request))


# Confirms the logged-in student's basket for the simulation.
def confirm_basket(drop_id: uuid.UUID, request: BasketConfirmRequest, service: CampusDropBasketService) -> BasketResponse:
    return run(lambda: service.confirm_basket(drop_id, request))


# Removes the logged-in student's basket.
def delete_basket(drop_id: uuid.UUID, service: CampusDropBasketService) -> BasketResponse:
    return run(lambda: service.delete_basket(drop_id))
