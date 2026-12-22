import uuid
from collections.abc import Callable
from datetime import datetime, timezone

from app.exceptions.swiggy_exceptions import SwiggyConnectionRequiredError
from app.integrations.swiggy.base import OrderHistoryAdapter
from app.integrations.swiggy.order_models import ProviderOrderDetails, ProviderOrderItem, ProviderOrderPricing
from app.integrations.swiggy.order_refs import OrderReferenceStore, order_reference_store
from app.schemas.swiggy_order_schema import (
    OrderDetailsResponse,
    OrderHistoryResponse,
    OrderPricingSummary,
    OrderSummary,
    PurchasedItem,
    PurchaseSnapshot,
)

LIVE_SOURCE = "swiggy_live"
# Swiggy's docs list no status values, so we accept ONLY an exact "delivered" and reject
# anything that looks cancelled/failed/refunded. Every other word counts as "not proven delivered".
DELIVERED_STATUSES = frozenset({"delivered"})
BLOCKED_STATUS_WORDS = ("cancel", "fail", "refund", "reject", "void")


# Decides if an order's provider status proves a completed purchase. Returns (eligible, reason).
def evaluate_purchase_status(order_status: str | None, post_status: str | None) -> tuple[bool, str]:
    statuses = [s.strip().lower() for s in (order_status, post_status) if s and s.strip()]
    if not statuses:
        return False, "The order has no status, so delivery cannot be confirmed."
    if any(word in status for status in statuses for word in BLOCKED_STATUS_WORDS):
        return False, "The order was cancelled, failed or refunded."
    if any(status in DELIVERED_STATUSES for status in statuses):
        return True, "Swiggy reports this order as delivered."
    return False, f"The order status ('{order_status or post_status}') is not recognised as delivered."


# Full purchase check for one order: Swiggy's answer must name exactly the order we asked for
# (missing or different identity always fails), and then the status must prove delivery.
def evaluate_purchase(details: ProviderOrderDetails) -> tuple[bool, str]:
    if details.provider_order_id is None:
        return False, "Swiggy's answer does not state which order it describes, so it cannot be verified."
    if not details.identity_confirmed():
        return False, "Swiggy's answer describes a different order, so it cannot be verified."
    return evaluate_purchase_status(details.order_status, details.post_status)


# Business logic for a student's own Swiggy orders: ownership checks and purchase verification.
class SwiggyOrderService:
    # Needs the data adapter, who is asking, and a way to find that user's current Swiggy connection id.
    def __init__(
        self,
        adapter: OrderHistoryAdapter,
        user_id: uuid.UUID,
        connection_lookup: Callable[[uuid.UUID], uuid.UUID | None],
        store: OrderReferenceStore = order_reference_store,
    ) -> None:
        self._adapter = adapter
        self._user_id = user_id
        self._connection_lookup = connection_lookup
        self._store = store

    # Returns the student's current connection id. Live data needs one; mock data has none.
    def _connection_id(self) -> uuid.UUID | None:
        connection_id = self._connection_lookup(self._user_id)
        if self._adapter.data_source == LIVE_SOURCE and connection_id is None:
            raise SwiggyConnectionRequiredError("Swiggy account is not connected")
        return connection_id

    # Lists the student's recent orders and gives each a temporary reference only they can use.
    async def get_my_orders(self, limit: int) -> OrderHistoryResponse:
        self._connection_id()  # fail fast in live mode if not connected
        summaries = await self._adapter.get_order_history(limit)
        connection_id = self._connection_id()  # re-read: the connection may have ended meanwhile
        refs = self._store.issue(self._user_id, connection_id, [s.order_id for s in summaries])
        orders = [
            OrderSummary(
                order_ref=ref,
                restaurant_id=s.restaurant_id,
                restaurant_name=s.restaurant_name,
                order_status=s.order_status,
                order_delivery_status=s.order_delivery_status,
                ordered_time=s.ordered_time,
                ordered_items_text=s.ordered_items_text,
                order_total=s.order_total_raw,
                is_active=s.is_active,
            )
            for ref, s in zip(refs, summaries)
        ]
        return OrderHistoryResponse(data_source=self._adapter.data_source, limit=limit, count=len(orders), orders=orders)

    # Looks up the provider order behind a reference, but only if this student was issued that reference.
    async def _fetch_owned_order(self, order_ref: str) -> ProviderOrderDetails:
        connection_id = self._connection_id()
        provider_order_id = self._store.resolve(self._user_id, connection_id, order_ref)
        return await self._adapter.get_order_details(provider_order_id)

    # Returns safe details of one of the student's own orders.
    async def get_my_order_details(self, order_ref: str) -> OrderDetailsResponse:
        details = await self._fetch_owned_order(order_ref)
        eligible, reason = evaluate_purchase(details)
        return OrderDetailsResponse(
            data_source=self._adapter.data_source,
            order_ref=order_ref,
            restaurant_id=details.restaurant_id,
            restaurant_name=details.restaurant_name,
            order_status=details.order_status,
            post_status=details.post_status,
            ordered_time=details.ordered_time,
            items=[_public_item(item) for item in details.items],
            pricing=_public_pricing(details.pricing),
            status_eligible_for_verified_review=eligible,
            verified_purchase=eligible and self._adapter.data_source == LIVE_SOURCE,
            eligibility_reason=self._reason_for(eligible, reason),
        )

    # Re-checks the order with Swiggy and returns a safe snapshot for Campus Finds (this is NOT a review).
    async def verify_purchase(self, order_ref: str) -> PurchaseSnapshot:
        details = await self._fetch_owned_order(order_ref)
        eligible, reason = evaluate_purchase(details)
        return PurchaseSnapshot(
            data_source=self._adapter.data_source,
            verified_purchase=eligible and self._adapter.data_source == LIVE_SOURCE,
            status_eligible=eligible,
            reason=self._reason_for(eligible, reason),
            order_ref=order_ref,
            restaurant_id=details.restaurant_id,
            restaurant_name=details.restaurant_name,
            order_status=details.order_status,
            ordered_time=details.ordered_time,
            items=[_public_item(item) for item in details.items],
            pricing=_public_pricing(details.pricing),
            verified_at=datetime.now(timezone.utc),
        )

    # Adds a warning to the reason when the data is fictional (mock data is never a real verified purchase).
    def _reason_for(self, eligible: bool, reason: str) -> str:
        if self._adapter.data_source != LIVE_SOURCE:
            return f"MOCK DATA - not a real Swiggy purchase. (Status rule result: {reason})"
        return reason


# Converts an internal item to the public item.
def _public_item(item: ProviderOrderItem) -> PurchasedItem:
    return PurchasedItem(**item.model_dump())


# Converts internal whole-order pricing to the public pricing (units stay unconfirmed, nothing is calculated).
def _public_pricing(pricing: ProviderOrderPricing) -> OrderPricingSummary:
    return OrderPricingSummary(**pricing.model_dump())
