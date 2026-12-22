"""Repeat-3 purchase verification.

Checks, through the student's OWN connected Swiggy account, how many separate delivered orders from the
same restaurant contain the same dish. Only distinct, identity-confirmed, delivered orders count; quantity
never adds to the count. Mock data never counts. Nothing here touches the database.
"""

import asyncio
import hashlib
import hmac
import re
import unicodedata
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from app.exceptions.campus_find_exceptions import PurchaseNotVerifiableError, VerificationNotPossibleError
from app.exceptions.swiggy_exceptions import SwiggyConnectionRequiredError, SwiggyTimeoutError
from app.integrations.swiggy.base import OrderHistoryAdapter
from app.integrations.swiggy.order_models import ProviderOrderDetails, ProviderOrderItem, ProviderOrderSummary
from app.integrations.swiggy.order_refs import OrderReferenceStore
from app.models.campus_find import LIVE_DATA_SOURCE, REQUIRED_PURCHASE_COUNT
from app.services.swiggy_order_service import BLOCKED_STATUS_WORDS, evaluate_purchase

HISTORY_LIMIT = 15  # Swiggy's documented maximum for get_food_orders
VERIFICATION_TIME_LIMIT_SECONDS = 90.0  # upper bound for one whole verification run
METHOD_ITEM_ID = "item_id"
METHOD_NORMALIZED_NAME = "normalized_name"


# Makes a dish name comparable: same Unicode form, lower case, no outer spaces, single inner spaces.
# This is NOT fuzzy matching: "Paneer Roll" and "Paneer Roll (Large)" stay different.
def normalize_dish_name(name: str) -> str:
    text = unicodedata.normalize("NFKC", name).casefold()
    return re.sub(r"\s+", " ", text).strip()


# Makes the secret HMAC-SHA256 fingerprint of a purchase (user + Swiggy order id).
# The raw Swiggy order id is never stored; this fingerprint cannot be turned back into it.
def purchase_fingerprint(secret: str, user_id: uuid.UUID, provider_order_id: str) -> str:
    message = f"nsut-bites:purchase:v1:{user_id}:{provider_order_id}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


# Which dish we are looking for: its Swiggy item id (if known) and its normalized name.
@dataclass(frozen=True)
class DishIdentity:
    item_id: str | None
    normalized_name: str


# Finds the one dish the student selected inside the verified original order.
# Fails if the dish is not there, if the choice is ambiguous, or if item id and name disagree.
def select_dish(items: list[ProviderOrderItem], item_id: str | None, dish_name: str | None) -> ProviderOrderItem:
    wanted_name = normalize_dish_name(dish_name) if dish_name else None
    if item_id:
        matches = [item for item in items if item.item_id == item_id]
    else:
        matches = [item for item in items if normalize_dish_name(item.name) == wanted_name]
    if not matches:
        raise PurchaseNotVerifiableError("DISH_NOT_IN_ORDER", "The selected dish is not in this order.")
    if len({normalize_dish_name(item.name) for item in matches}) > 1 or (not item_id and len(matches) > 1):
        raise PurchaseNotVerifiableError(
            "AMBIGUOUS_DISH_SELECTION",
            "This order has more than one line for that dish, so the selection is ambiguous.",
        )
    selected = matches[0]
    if wanted_name and normalize_dish_name(selected.name) != wanted_name:
        raise PurchaseNotVerifiableError(
            "DISH_SELECTION_MISMATCH", "The item id and dish name point to different dishes."
        )
    return selected


# Decides whether one order contains the dish. Returns the matching method used, or None for "no match".
# Item ids are used first when both sides have them; otherwise the exact normalized name is used.
# Ambiguous orders (two lines with the same name) and conflicting item ids never count.
def match_dish(items: list[ProviderOrderItem], dish: DishIdentity) -> str | None:
    if dish.item_id and any(item.item_id for item in items):
        id_matches = [item for item in items if item.item_id == dish.item_id]
        if not id_matches:
            return None
        if len({normalize_dish_name(item.name) for item in id_matches}) > 1:
            return None  # one id used for differently named lines: conflicting data
        return METHOD_ITEM_ID
    name_matches = [item for item in items if normalize_dish_name(item.name) == dish.normalized_name]
    if len(name_matches) != 1:
        return None  # 0 = a different dish, 2+ = ambiguous
    if dish.item_id and name_matches[0].item_id and name_matches[0].item_id != dish.item_id:
        return None  # same name but a different item id: a different variant
    return METHOD_NORMALIZED_NAME


# Says whether the history summary itself shows an order that cannot count (still active, or cancelled etc.).
def _summary_blocks(summary: ProviderOrderSummary) -> bool:
    if summary.is_active:
        return True
    statuses = [s.lower() for s in (summary.order_status, summary.order_delivery_status) if s]
    return any(word in status for status in statuses for word in BLOCKED_STATUS_WORDS)


# The verified original purchase the student selected (raw order id stays in memory only).
@dataclass
class VerifiedOriginal:
    provider_order_id: str
    fingerprint: str
    data_source: str
    restaurant_id: str
    restaurant_name: str | None
    item: ProviderOrderItem
    dish: DishIdentity
    order_total_paise: int | None
    discount_paise: int | None


# The result of one counting run. verified_count is None when it could not be calculated at all.
@dataclass
class RepeatCount:
    verified_count: int | None
    method: str | None
    reason: str


# Runs purchase verification for ONE student through THEIR current Swiggy connection.
class RepeatPurchaseService:
    # Needs the order adapter, the student, their connection lookup, the reference store and the HMAC secret.
    def __init__(
        self,
        adapter: OrderHistoryAdapter,
        user_id: uuid.UUID,
        connection_lookup: Callable[[uuid.UUID], uuid.UUID | None],
        store: OrderReferenceStore,
        fingerprint_secret: str,
        max_detail_lookups: int = HISTORY_LIMIT,
    ) -> None:
        self._adapter = adapter
        self._user_id = user_id
        self._connection_lookup = connection_lookup
        self._store = store
        self._secret = fingerprint_secret
        self._max_detail_lookups = max_detail_lookups

    # Tells where the purchase data comes from ("swiggy_live" or "mock").
    @property
    def data_source(self) -> str:
        return self._adapter.data_source

    # Returns the student's current connection id; live data needs a connected Swiggy account.
    def require_connection(self) -> uuid.UUID | None:
        connection_id = self._connection_lookup(self._user_id)
        if self.data_source == LIVE_DATA_SOURCE and connection_id is None:
            raise SwiggyConnectionRequiredError("Swiggy account is not connected")
        return connection_id

    # Makes this student's fingerprint for a Swiggy order id.
    def fingerprint(self, provider_order_id: str) -> str:
        return purchase_fingerprint(self._secret, self._user_id, provider_order_id)

    # Verifies the purchase behind an order_ref and counts matching purchases in the available history.
    async def verify_new_purchase(
        self, order_ref: str, item_id: str | None, dish_name: str | None
    ) -> tuple[VerifiedOriginal, RepeatCount]:
        connection_id = self.require_connection()
        order_id = self._store.resolve(self._user_id, connection_id, order_ref)  # only the owner's own refs work
        async with self._time_limit():
            history = await self._adapter.get_order_history(HISTORY_LIMIT)
            summaries = {summary.order_id: summary for summary in history}
            (original,) = await self._adapter.get_many_order_details([order_id])
            self._check_original(original)
            restaurant_id = self._restaurant_of(original, summaries.get(order_id))
            item = select_dish(original.items, item_id, dish_name)
            dish = DishIdentity(item.item_id, normalize_dish_name(item.name))
            if self.data_source != LIVE_DATA_SOURCE:
                count = RepeatCount(0, None, "MOCK_DATA_NOT_VERIFIABLE")  # mock purchases never count
            else:
                count = await self._count(original, history, summaries, restaurant_id, dish)
        self._ensure_same_connection(connection_id)
        summary = summaries.get(order_id)
        return (
            VerifiedOriginal(
                provider_order_id=order_id,
                fingerprint=self.fingerprint(order_id),
                data_source=self.data_source,
                restaurant_id=restaurant_id,
                restaurant_name=(summary.restaurant_name if summary else None) or original.restaurant_name,
                item=item,
                dish=dish,
                order_total_paise=original.pricing.order_total_paise,
                discount_paise=original.pricing.discount_paise,
            ),
            count,
        )

    # Re-checks a saved review: finds the original purchase again by its fingerprint in the CURRENT account's
    # history, confirms it, and recalculates the count from this single scan (never added to older counts).
    async def reverify(self, fingerprint: str, restaurant_id: str, dish: DishIdentity) -> RepeatCount:
        connection_id = self.require_connection()
        async with self._time_limit():
            history = await self._adapter.get_order_history(HISTORY_LIMIT)
            summaries = {summary.order_id: summary for summary in history}
            original_id = next((oid for oid in summaries if hmac.compare_digest(self.fingerprint(oid), fingerprint)), None)
            if original_id is None:
                # Not in the recent history of THIS account: we cannot prove the account is the same one.
                return RepeatCount(None, None, "ORIGINAL_PURCHASE_NOT_ACCESSIBLE")
            (original,) = await self._adapter.get_many_order_details([original_id])
            try:
                self._check_original(original)
                if self._restaurant_of(original, summaries[original_id]) != restaurant_id:
                    return RepeatCount(None, None, "ORIGINAL_PURCHASE_NOT_VERIFIED")
            except PurchaseNotVerifiableError:
                return RepeatCount(None, None, "ORIGINAL_PURCHASE_NOT_VERIFIED")
            if match_dish(original.items, dish) is None:
                return RepeatCount(None, None, "ORIGINAL_PURCHASE_NOT_VERIFIED")
            count = await self._count(original, history, summaries, restaurant_id, dish)
        self._ensure_same_connection(connection_id)
        return count

    # Fails unless Swiggy's answer names exactly the requested order and shows it as delivered.
    @staticmethod
    def _check_original(original: ProviderOrderDetails) -> None:
        if original.provider_order_id is None:
            raise PurchaseNotVerifiableError(
                "ORDER_IDENTITY_MISSING", "Swiggy's answer does not say which order it is, so it cannot be verified."
            )
        if not original.identity_confirmed():
            raise PurchaseNotVerifiableError(
                "ORDER_IDENTITY_MISMATCH", "Swiggy's answer describes a different order, so it cannot be verified."
            )
        eligible, _ = evaluate_purchase(original)
        if not eligible:
            raise PurchaseNotVerifiableError(
                "ORDER_NOT_DELIVERED", "Only delivered orders can be reviewed (this order is not confirmed as delivered)."
            )

    # Works out the restaurant id from the history summary and the details; both must agree when both exist.
    @staticmethod
    def _restaurant_of(original: ProviderOrderDetails, summary: ProviderOrderSummary | None) -> str:
        from_summary = summary.restaurant_id if summary else None
        if from_summary and original.restaurant_id and from_summary != original.restaurant_id:
            raise PurchaseNotVerifiableError("RESTAURANT_MISMATCH", "Swiggy returned conflicting restaurant details.")
        restaurant_id = from_summary or original.restaurant_id
        if not restaurant_id:
            raise PurchaseNotVerifiableError(
                "RESTAURANT_IDENTITY_UNAVAILABLE", "Swiggy did not return a reliable restaurant id for this order."
            )
        return restaurant_id

    # Counts distinct delivered orders from the same restaurant that contain the dish (the original included).
    # Other candidate orders are checked through their own order details, one call at a time.
    async def _count(
        self,
        original: ProviderOrderDetails,
        history: list[ProviderOrderSummary],
        summaries: dict[str, ProviderOrderSummary],
        restaurant_id: str,
        dish: DishIdentity,
    ) -> RepeatCount:
        candidate_ids: list[str] = []
        for summary in history:
            if (summary.order_id != original.order_id and summary.order_id not in candidate_ids
                    and summary.restaurant_id == restaurant_id and not _summary_blocks(summary)):
                candidate_ids.append(summary.order_id)
        candidate_ids = candidate_ids[: max(0, self._max_detail_lookups - 1)]
        others = await self._adapter.get_many_order_details(candidate_ids) if candidate_ids else []
        counted: set[str] = set()
        methods: set[str] = set()
        for details in [original, *others]:
            summary = summaries.get(details.order_id)
            if details.order_id in counted or not details.identity_confirmed():
                continue
            if summary is not None and (summary.restaurant_id not in (None, restaurant_id) or _summary_blocks(summary)):
                continue
            if details.restaurant_id and details.restaurant_id != restaurant_id:
                continue
            if summary is None and details is not original:
                continue
            if not evaluate_purchase(details)[0]:
                continue
            method = match_dish(details.items, dish)
            if method:
                counted.add(details.order_id)
                methods.add(method)
        method_used = None if not methods else (METHOD_NORMALIZED_NAME if METHOD_NORMALIZED_NAME in methods else METHOD_ITEM_ID)
        reason = "REPEAT_VERIFIED" if len(counted) >= REQUIRED_PURCHASE_COUNT else "NEEDS_MORE_PURCHASES"
        return RepeatCount(len(counted), method_used, reason)

    # Fails if the student's Swiggy connection changed (or ended) while verification was running.
    def _ensure_same_connection(self, connection_id: uuid.UUID | None) -> None:
        if self._connection_lookup(self._user_id) != connection_id:
            raise VerificationNotPossibleError(
                "SWIGGY_CONNECTION_CHANGED",
                "Your Swiggy connection changed during verification, so the results were not used. Please try again.",
            )

    # Puts an overall time limit on one verification run (each Swiggy call also has its own timeout).
    def _time_limit(self) -> "_VerificationTimeLimit":
        return _VerificationTimeLimit(VERIFICATION_TIME_LIMIT_SECONDS)


# Async context manager that turns "took too long" into our normal Swiggy timeout error.
class _VerificationTimeLimit:
    # Remembers the time limit in seconds.
    def __init__(self, seconds: float) -> None:
        self._timeout = asyncio.timeout(seconds)

    # Starts the timer.
    async def __aenter__(self) -> None:
        await self._timeout.__aenter__()

    # Stops the timer; a timeout becomes SwiggyTimeoutError.
    async def __aexit__(self, exc_type, exc, tb) -> bool:
        try:
            await self._timeout.__aexit__(exc_type, exc, tb)
        except TimeoutError:
            raise SwiggyTimeoutError("Swiggy did not respond in time") from None
        return False
