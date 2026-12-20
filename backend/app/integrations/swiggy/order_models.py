"""Internal, already-cleaned shapes of Swiggy order data.

The adapters build these from provider responses and DROP every private field
(phone numbers, addresses, coordinates, customer ids, payment method, coupon codes).
They hold the provider's real order id, so they must never be sent to API clients directly;
the order service converts them into public schemas that carry only a temporary order_ref.
"""

from pydantic import BaseModel


# One order in the history list (provider order id is internal only).
class ProviderOrderSummary(BaseModel):
    order_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    order_status: str | None = None
    order_delivery_status: str | None = None
    ordered_time: str | None = None
    ordered_items_text: str | None = None
    order_total_raw: str | None = None  # exactly as Swiggy sent it; unit not confirmed
    is_active: bool | None = None


# One purchased item with the prices exactly as Swiggy sent them (numbers parsed, units not converted).
class ProviderOrderItem(BaseModel):
    item_id: str | None = None
    external_item_id: str | None = None
    name: str
    quantity: int | None = None
    base_price: float | None = None
    final_price: float | None = None
    packing_charges: float | None = None
    is_veg: bool | None = None


# The whole-order money fields exactly as Swiggy sent them. Units are NOT confirmed.
class ProviderOrderPricing(BaseModel):
    item_total: float | None = None
    order_total: float | None = None
    order_discount: float | None = None
    coupon_discount: float | None = None
    delivery_charge: float | None = None
    tax: float | None = None
    is_coupon_applied: bool | None = None


# The cleaned details of one order.
class ProviderOrderDetails(BaseModel):
    order_id: str
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    order_status: str | None = None
    post_status: str | None = None
    ordered_time: str | None = None
    items: list[ProviderOrderItem] = []
    pricing: ProviderOrderPricing = ProviderOrderPricing()
