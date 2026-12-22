"""Fictional Swiggy order data and a stub adapter for Campus Finds tests.

Nothing here talks to Swiggy. Every id, name and amount is made up.
"""

import asyncio
import uuid
from dataclasses import dataclass, field

from app.integrations.swiggy.order_models import (
    ProviderOrderDetails,
    ProviderOrderItem,
    ProviderOrderPricing,
    ProviderOrderSummary,
)
from app.integrations.swiggy.order_refs import OrderReferenceStore
from app.services.repeat_purchase_service import RepeatPurchaseService

SECRET = "test-only-fingerprint-secret-" + "x" * 32
LIVE = "swiggy_live"

_IDENTITY_FROM_ID = object()  # marker: the answer names exactly the requested order


# Makes one fictional purchased item (prices in paise, shown with "₹" in the real text format).
def item(name: str = "Paneer Roll", quantity: int = 1, item_id: str | None = None, line_price_paise: int | None = 18000,
         is_veg: bool | None = True) -> ProviderOrderItem:
    return ProviderOrderItem(name=name, quantity=quantity, item_id=item_id, line_price_paise=line_price_paise,
                             final_price=None if line_price_paise is None else line_price_paise / 100, is_veg=is_veg)


# Makes fictional order details. identity defaults to "names exactly this order"; pass None or another id to break it.
def details(order_id: str, items: list[ProviderOrderItem] | None = None, status: str | None = "Delivered",
            identity: object = _IDENTITY_FROM_ID, restaurant_id: str | None = None,
            order_total_paise: int | None = 21500, discount_paise: int | None = None) -> ProviderOrderDetails:
    return ProviderOrderDetails(
        order_id=order_id,
        provider_order_id=order_id if identity is _IDENTITY_FROM_ID else identity,  # type: ignore[arg-type]
        restaurant_id=restaurant_id,
        order_status=status,
        items=items if items is not None else [item()],
        pricing=ProviderOrderPricing(order_total_paise=order_total_paise, discount_paise=discount_paise),
    )


# Makes one fictional order-history entry.
def summary(order_id: str, restaurant_id: str | None = "rest-1", status: str = "DELIVERED",
            name: str = "Fixture Kitchen", is_active: bool = False) -> ProviderOrderSummary:
    return ProviderOrderSummary(order_id=order_id, restaurant_id=restaurant_id, restaurant_name=name,
                                order_status=status, is_active=is_active)


# A pretend Swiggy account: its order history and order details. Records every call it receives.
@dataclass
class StubOrders:
    history: list[ProviderOrderSummary] = field(default_factory=list)
    orders: dict[str, ProviderOrderDetails] = field(default_factory=dict)
    data_source: str = LIVE
    error: Exception | None = None
    delay: float = 0.0
    history_limits: list[int] = field(default_factory=list)
    detail_calls: list[list[str]] = field(default_factory=list)

    # Adds one order to the history and its details (newest first, like Swiggy).
    def add(self, order_summary: ProviderOrderSummary, order_details: ProviderOrderDetails) -> None:
        self.history.insert(0, order_summary)
        self.orders[order_details.order_id] = order_details

    # Returns the history (at most "limit" entries), or fails if an error was prepared.
    async def get_order_history(self, limit: int) -> list[ProviderOrderSummary]:
        self.history_limits.append(limit)
        if self.error:
            raise self.error
        await asyncio.sleep(self.delay)
        return self.history[:limit]

    # Returns one order's details.
    async def get_order_details(self, order_id: str) -> ProviderOrderDetails:
        return (await self.get_many_order_details([order_id]))[0]

    # Returns several orders' details and records which ids were asked for.
    async def get_many_order_details(self, order_ids: list[str]) -> list[ProviderOrderDetails]:
        self.detail_calls.append(list(order_ids))
        if self.error:
            raise self.error
        await asyncio.sleep(self.delay)
        return [self.orders[order_id] for order_id in order_ids]

    # Every order-details id requested so far.
    def requested_ids(self) -> list[str]:
        return [order_id for call in self.detail_calls for order_id in call]


# Fictional students' Swiggy accounts and connections, plus a reference store.
@dataclass
class FakeSwiggyWorld:
    store: OrderReferenceStore = field(default_factory=OrderReferenceStore)
    accounts: dict[uuid.UUID, StubOrders] = field(default_factory=dict)
    connections: dict[uuid.UUID, uuid.UUID] = field(default_factory=dict)

    # Returns (creating if needed) the Swiggy account and an active connection for a student.
    def account(self, user_id: uuid.UUID) -> StubOrders:
        self.connections.setdefault(user_id, uuid.uuid4())
        return self.accounts.setdefault(user_id, StubOrders())

    # Finds a student's current connection id (None = not connected).
    def lookup(self, user_id: uuid.UUID) -> uuid.UUID | None:
        return self.connections.get(user_id)

    # Issues an order_ref for one of the student's orders, as listing GET /swiggy/orders would.
    def ref(self, user_id: uuid.UUID, order_id: str) -> str:
        return self.store.issue(user_id, self.lookup(user_id), [order_id])[0]

    # Builds the Repeat-3 checker for a student, using their own pretend account (never reconnects them).
    def service(self, user_id: uuid.UUID) -> RepeatPurchaseService:
        account = self.accounts.setdefault(user_id, StubOrders())
        return RepeatPurchaseService(account, user_id, self.lookup, self.store, SECRET, 15)


# Adds "count" delivered orders of the same dish from the same restaurant; returns their order ids.
def add_purchases(account: StubOrders, count: int, prefix: str = "9000", dish: str = "Paneer Roll",
                  restaurant_id: str = "rest-1", item_id: str | None = None, quantity: int = 1) -> list[str]:
    order_ids = []
    for _ in range(count):
        order_id = f"{prefix}{len(account.orders) + 1:03d}"
        account.add(summary(order_id, restaurant_id),
                    details(order_id, [item(dish, quantity=quantity, item_id=item_id)]))
        order_ids.append(order_id)
    return order_ids
