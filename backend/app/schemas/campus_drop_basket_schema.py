"""Request and response shapes for a Campus Drop's simulated menu and students' simulated baskets.

Prices and totals are ALWAYS calculated by the backend. Requests never accept a price, a total, a status
or a data source: unknown fields are refused (extra="forbid").
"""

import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from app.models.campus_drop_basket_item import MAX_QUANTITY_PER_ITEM
from app.models.campus_drop_menu_item import MAX_MENU_PRICE_PAISE

MAX_ITEMS_PER_BASKET = 20

MenuDataSource = Literal["demo", "operator_simulated"]
BasketStatus = Literal["not_created", "draft", "confirmed", "finalized"]
EstimateStatus = Literal["none", "provisional", "finalized"]

MENU_PRICE_NOTE = (
    "Simulated menu price in paise (100 paise = Rs 1) set inside NSUT Bites. It is not a verified Swiggy price. "
    "To look at a real restaurant menu, use GET /api/v1/restaurants/{restaurant_id}/menu (read-only)."
)
BASKET_SIMULATION_NOTICE = (
    "Simulation only: this basket is not a Swiggy cart or order, and nothing is paid. No Swiggy order is placed, "
    "no Swiggy cart is changed and no payment is started."
)
CHARGES_NOTE = (
    "Estimates exclude taxes, packaging charges, platform fees and discounts. They are not a checkout price, "
    "not an actual Swiggy delivery charge and not a guaranteed saving."
)


# Trims a text value (single spaces) and refuses a blank one.
def _clean_text(value: str) -> str:
    cleaned = " ".join(value.split())
    if not cleaned:
        raise ValueError("must not be blank")
    return cleaned


# ---------- menu ----------


# What an operator sends to add a dish to a drop's simulated menu. The data source is set by the backend.
class MenuItemCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=300)
    # Whole paise only (8900 = Rs 89). Strict: "8900" (text) or 89.5 (decimal) are refused.
    price_paise: Annotated[int, Field(strict=True, ge=0, le=MAX_MENU_PRICE_PAISE)]
    is_veg: Annotated[bool, Field(strict=True)] | None = None
    is_available: Annotated[bool, Field(strict=True)] = True
    # Optional Swiggy dish id the operator looked at; stored only as an unverified reference.
    provider_item_id: str | None = Field(default=None, min_length=1, max_length=100)

    # Trims the name and refuses one that is only spaces.
    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return _clean_text(value)

    # Trims the description; an empty one is stored as "no description".
    @field_validator("description")
    @classmethod
    def clean_description(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.strip() or None


# One dish on a drop's simulated menu.
class MenuItemResponse(BaseModel):
    id: uuid.UUID
    campus_drop_id: uuid.UUID
    name: str
    description: str | None
    price_paise: int
    is_veg: bool | None
    is_available: bool
    data_source: MenuDataSource
    provider_item_id: str | None
    is_verified_swiggy_price: bool = False
    price_note: str = MENU_PRICE_NOTE


# The simulated menu of one drop.
class MenuListResponse(BaseModel):
    campus_drop_id: uuid.UUID
    restaurant_name: str
    items: list[MenuItemResponse]
    count: int
    price_note: str = MENU_PRICE_NOTE


# ---------- basket ----------


# One line of a basket request: which dish and how many. No price is accepted.
class BasketItemRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    menu_item_id: uuid.UUID
    quantity: Annotated[int, Field(strict=True, ge=1, le=MAX_QUANTITY_PER_ITEM)]


# The whole basket a student wants (it REPLACES the old one). An empty list makes an empty draft basket.
class BasketReplaceRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    items: list[BasketItemRequest] = Field(max_length=MAX_ITEMS_PER_BASKET)

    # Refuses the same dish twice (change its quantity instead).
    @field_validator("items")
    @classmethod
    def no_duplicate_dishes(cls, items: list[BasketItemRequest]) -> list[BasketItemRequest]:
        ids = [item.menu_item_id for item in items]
        if len(ids) != len(set(ids)):
            raise ValueError("each menu_item_id may appear only once; change its quantity instead")
        return items


# Explicit agreement to take part in the simulation. Only the exact value true is accepted.
class BasketConfirmRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    confirm_simulation: Literal[True]


# One saved basket line, with the server's price snapshot.
class BasketItemResponse(BaseModel):
    menu_item_id: uuid.UUID
    item_name: str
    quantity: int
    unit_price_paise: int
    line_total_paise: int


# The logged-in student's own basket in one drop, with the delivery split estimate.
# estimate_status: "provisional" = would apply if the drop were finalized now (it can still change);
# "finalized" = frozen at finalization; "none" = no estimate (basket empty, unconfirmed, or not counted).
class BasketResponse(BaseModel):
    campus_drop_id: uuid.UUID
    status: BasketStatus
    items: list[BasketItemResponse]
    item_count: int
    food_subtotal_paise: int
    estimated_delivery_share_paise: int | None
    estimated_total_paise: int | None
    estimate_status: EstimateStatus
    # Baskets counted in the delivery split: live count before finalization, frozen count after it.
    confirmed_participant_count: int
    group_delivery_fee_paise: int
    is_joined: bool
    included_in_delivery_split: bool
    can_edit: bool
    confirmed_at: datetime | None
    finalized_at: datetime | None
    message: str
    is_simulated: bool = True
    simulation_notice: str = BASKET_SIMULATION_NOTICE
    charges_note: str = CHARGES_NOTE
