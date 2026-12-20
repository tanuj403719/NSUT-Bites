from datetime import datetime
from typing import Literal

from pydantic import BaseModel

from app.schemas.restaurant_schema import DataSource

# Shown with every money amount: Swiggy's docs do not say whether amounts are rupees or paise.
PRICE_NOTE = (
    "Amounts are exactly as Swiggy sent them. Their unit (rupees or paise) is NOT confirmed, "
    "so they are not converted."
)


# One past order in the list. "order_ref" is a temporary reference, NOT Swiggy's real order id.
class OrderSummary(BaseModel):
    order_ref: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    order_status: str | None = None
    order_delivery_status: str | None = None
    ordered_time: str | None = None
    ordered_items_text: str | None = None
    order_total: str | None = None  # raw text from Swiggy, unit not confirmed
    is_active: bool | None = None


# The student's recent orders.
class OrderHistoryResponse(BaseModel):
    data_source: DataSource
    limit: int
    count: int
    orders: list[OrderSummary]
    price_units_confirmed: bool = False
    price_note: str = PRICE_NOTE


# One purchased item. Prices are per the item as Swiggy sent them; no order discount is placed on items.
class PurchasedItem(BaseModel):
    item_id: str | None = None  # Swiggy's own item id
    external_item_id: str | None = None
    name: str
    quantity: int | None = None
    base_price: float | None = None
    final_price: float | None = None
    packing_charges: float | None = None
    is_veg: bool | None = None


# Whole-order money fields. Discounts belong to the WHOLE order, never to one item, and they say
# nothing about whether the same discount is available to anyone else. No percentages are computed.
class OrderPricingSummary(BaseModel):
    item_total: float | None = None
    order_total: float | None = None
    order_discount: float | None = None
    coupon_discount: float | None = None
    delivery_charge: float | None = None
    tax: float | None = None
    is_coupon_applied: bool | None = None
    price_units_confirmed: bool = False
    price_unit: Literal["unconfirmed"] = "unconfirmed"
    price_note: str = PRICE_NOTE


# Safe details of one order owned by the current student (no address, phone, customer id or payment info).
class OrderDetailsResponse(BaseModel):
    data_source: DataSource
    order_ref: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    order_status: str | None = None
    post_status: str | None = None
    ordered_time: str | None = None
    items: list[PurchasedItem]
    pricing: OrderPricingSummary
    status_eligible_for_verified_review: bool  # the status rule alone says "delivered"
    verified_purchase: bool  # True only for real (live) Swiggy data that passed the status rule
    eligibility_reason: str


# A safe purchase snapshot for the future Campus Finds module. It is NOT a review.
# Campus Finds must check "verified_purchase"; mock data can never set it to True.
class PurchaseSnapshot(BaseModel):
    data_source: DataSource
    verified_purchase: bool
    status_eligible: bool
    reason: str
    order_ref: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    order_status: str | None = None
    ordered_time: str | None = None
    items: list[PurchasedItem]
    pricing: OrderPricingSummary
    verified_at: datetime
