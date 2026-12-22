"""Repeat-3 verification rules, tested with fictional Swiggy data (no network, no database)."""

import asyncio
import uuid
from decimal import Decimal

import pytest

from app.exceptions.campus_find_exceptions import PurchaseNotVerifiableError, VerificationNotPossibleError
from app.exceptions.swiggy_exceptions import SwiggyOrderReferenceError, SwiggyTimeoutError
from app.integrations.swiggy import adapter as adapter_module
from app.integrations.swiggy.adapter import SwiggyFoodAdapter, _parse_order_text
from app.integrations.swiggy.mock_adapter import MockSwiggyAdapter
from app.integrations.swiggy.order_refs import OrderReferenceStore
from app.services import repeat_purchase_service as repeat_module
from app.services.repeat_purchase_service import (
    DishIdentity,
    RepeatPurchaseService,
    match_dish,
    normalize_dish_name,
    purchase_fingerprint,
    select_dish,
)
from app.utils.money import labelled_rupees_to_paise, rupees_to_paise
from tests.order_fakes import SECRET, FakeSwiggyWorld, add_purchases, details, item, summary


# Runs the Repeat-3 check for a new review of the given order and returns (original, count).
def verify_new(world: FakeSwiggyWorld, user: uuid.UUID, order_id: str, dish: str | None = "Paneer Roll",
               item_id: str | None = None):
    return asyncio.run(world.service(user).verify_new_purchase(world.ref(user, order_id), item_id, dish))


# A student, their pretend Swiggy account, and the fake world around them.
@pytest.fixture()
def world_user() -> tuple[FakeSwiggyWorld, uuid.UUID]:
    world = FakeSwiggyWorld()
    user = uuid.uuid4()
    world.account(user)
    return world, user


# ---------- counting ----------


# One, two and three purchases of the same dish give counts of 1, 2 and 3.
@pytest.mark.parametrize("purchases", [1, 2, 3])
def test_count_matches_number_of_purchases(world_user, purchases: int) -> None:
    world, user = world_user
    order_ids = add_purchases(world.account(user), purchases)
    _, count = verify_new(world, user, order_ids[0])
    assert count.verified_count == purchases
    assert count.reason == ("REPEAT_VERIFIED" if purchases >= 3 else "NEEDS_MORE_PURCHASES")


# One order with three Paneer Rolls counts as ONE purchase.
def test_quantity_does_not_increase_count(world_user) -> None:
    world, user = world_user
    (order_id,) = add_purchases(world.account(user), 1, quantity=3)
    original, count = verify_new(world, user, order_id)
    assert count.verified_count == 1 and original.item.quantity == 3


# The same order listed twice in the history is fetched and counted only once.
def test_duplicate_order_ids_counted_once(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    first, second = add_purchases(account, 2)
    account.history.append(summary(second))  # Swiggy lists one order twice
    _, count = verify_new(world, user, first)
    assert count.verified_count == 2
    assert account.requested_ids().count(second) == 1


# The same dish from ANOTHER restaurant does not count.
def test_other_restaurant_not_counted(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    (original,) = add_purchases(account, 1)
    add_purchases(account, 2, restaurant_id="rest-2")
    _, count = verify_new(world, user, original)
    assert count.verified_count == 1
    assert not any(order_id in account.requested_ids() for order_id in ("9000002", "9000003"))


# A different dish from the SAME restaurant does not count, and neither does a variant like "(Large)".
@pytest.mark.parametrize("other_dish", ["Veg Roll", "Paneer Roll (Large)", "Paneer Rolls"])
def test_different_dish_not_counted(world_user, other_dish: str) -> None:
    world, user = world_user
    account = world.account(user)
    (original,) = add_purchases(account, 1)
    add_purchases(account, 2, dish=other_dish)
    _, count = verify_new(world, user, original)
    assert count.verified_count == 1


# Exact normalized names match despite case, spacing and Unicode form (no fuzzy matching).
def test_exact_normalized_name_matching(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    (original,) = add_purchases(account, 1)
    add_purchases(account, 1, dish="  PANEER    roll ")
    add_purchases(account, 1, dish="Ｐａｎｅｅｒ Roll")  # full-width letters: same text after NFKC
    _, count = verify_new(world, user, original)
    assert count.verified_count == 3 and count.method == "normalized_name"


# With stable item ids, a renamed line with the same id counts; the same name with another id does not.
def test_item_id_matching(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    (original,) = add_purchases(account, 1, item_id="item-7")
    add_purchases(account, 1, dish="Paneer Roll (new recipe)", item_id="item-7")
    add_purchases(account, 1, item_id="item-8")  # same name, different id = a different variant
    created, count = verify_new(world, user, original, dish=None, item_id="item-7")
    assert count.verified_count == 2 and count.method == "item_id"
    assert created.dish == DishIdentity("item-7", "paneer roll")


# An order with two lines of the same name (no ids) is ambiguous and does not count.
def test_ambiguous_items_not_counted(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    (original,) = add_purchases(account, 1)
    account.add(summary("9000777"), details("9000777", [item(), item(quantity=2)]))
    _, count = verify_new(world, user, original)
    assert count.verified_count == 1


# Selecting an ambiguous dish in the original order is refused.
def test_ambiguous_selection_rejected(world_user) -> None:
    world, user = world_user
    world.account(user).add(summary("9000555"), details("9000555", [item(), item(quantity=2)]))
    with pytest.raises(PurchaseNotVerifiableError) as error:
        verify_new(world, user, "9000555")
    assert error.value.code == "AMBIGUOUS_DISH_SELECTION"


# Cancelled, refunded, undelivered and unknown statuses never count.
@pytest.mark.parametrize("status", ["Cancelled", "Refunded", "Preparing", "Out for delivery", "Mystery", None])
def test_ineligible_statuses_not_counted(world_user, status: str | None) -> None:
    world, user = world_user
    account = world.account(user)
    (original,) = add_purchases(account, 1)
    account.add(summary("9000444", status="DELIVERED"), details("9000444", status=status))
    _, count = verify_new(world, user, original)
    assert count.verified_count == 1


# An active order (according to the history) is not counted even if details look delivered.
def test_active_order_not_counted(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    (original,) = add_purchases(account, 1)
    account.add(summary("9000333", is_active=True), details("9000333"))
    _, count = verify_new(world, user, original)
    assert count.verified_count == 1 and "9000333" not in account.requested_ids()


# The original order must be delivered.
@pytest.mark.parametrize("status", ["Cancelled", "Refunded", "Preparing", "Mystery"])
def test_original_must_be_delivered(world_user, status: str) -> None:
    world, user = world_user
    world.account(user).add(summary("9000222"), details("9000222", status=status))
    with pytest.raises(PurchaseNotVerifiableError) as error:
        verify_new(world, user, "9000222")
    assert error.value.code == "ORDER_NOT_DELIVERED"


# Missing or mismatched order identity: the original is refused, and other orders do not count.
@pytest.mark.parametrize("identity, code", [(None, "ORDER_IDENTITY_MISSING"), ("1234567", "ORDER_IDENTITY_MISMATCH")])
def test_order_identity_is_required(world_user, identity: str | None, code: str) -> None:
    world, user = world_user
    account = world.account(user)
    account.add(summary("9000111"), details("9000111", identity=identity))
    with pytest.raises(PurchaseNotVerifiableError) as error:
        verify_new(world, user, "9000111")
    assert error.value.code == code
    (original,) = add_purchases(account, 1)
    _, count = verify_new(world, user, original)
    assert count.verified_count == 1  # the order with bad identity is not counted


# The dish must be in the selected order, and item id and name must agree.
def test_dish_must_be_in_order(world_user) -> None:
    world, user = world_user
    (order_id,) = add_purchases(world.account(user), 1, item_id="item-1")
    with pytest.raises(PurchaseNotVerifiableError) as error:
        verify_new(world, user, order_id, dish="Biryani")
    assert error.value.code == "DISH_NOT_IN_ORDER"
    with pytest.raises(PurchaseNotVerifiableError) as error:
        verify_new(world, user, order_id, dish="Biryani", item_id="item-1")
    assert error.value.code == "DISH_SELECTION_MISMATCH"


# Restaurant identity must be known and consistent.
def test_restaurant_identity_required(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    account.add(summary("9000901", restaurant_id=None), details("9000901"))
    with pytest.raises(PurchaseNotVerifiableError) as error:
        verify_new(world, user, "9000901")
    assert error.value.code == "RESTAURANT_IDENTITY_UNAVAILABLE"
    account.add(summary("9000902", restaurant_id="rest-1"), details("9000902", restaurant_id="rest-9"))
    with pytest.raises(PurchaseNotVerifiableError) as error:
        verify_new(world, user, "9000902")
    assert error.value.code == "RESTAURANT_MISMATCH"


# ---------- ownership, accounts and connections ----------


# Another student's order_ref, an expired one, and one from an old connection are all refused.
def test_order_reference_must_be_own_and_fresh(world_user) -> None:
    world, user = world_user
    (order_id,) = add_purchases(world.account(user), 1)
    ref = world.ref(user, order_id)
    other = uuid.uuid4()
    world.account(other)
    with pytest.raises(SwiggyOrderReferenceError):
        asyncio.run(world.service(other).verify_new_purchase(ref, None, "Paneer Roll"))
    world.store._refs[ref].expires_at = 0  # expired
    with pytest.raises(SwiggyOrderReferenceError):
        asyncio.run(world.service(user).verify_new_purchase(ref, None, "Paneer Roll"))
    fresh = world.ref(user, order_id)
    world.connections[user] = uuid.uuid4()  # reconnected: old references no longer work
    with pytest.raises(SwiggyOrderReferenceError):
        asyncio.run(world.service(user).verify_new_purchase(fresh, None, "Paneer Roll"))


# If the Swiggy connection changes while verification runs, the result is thrown away.
def test_connection_change_during_verification(world_user) -> None:
    world, user = world_user
    (order_id,) = add_purchases(world.account(user), 1)
    ref = world.ref(user, order_id)
    service = world.service(user)
    original_lookup = world.lookup
    calls = {"n": 0}

    # Returns the real connection first, then a different one (as if the student reconnected meanwhile).
    def changing_lookup(user_id: uuid.UUID) -> uuid.UUID | None:
        calls["n"] += 1
        return original_lookup(user_id) if calls["n"] == 1 else uuid.uuid4()

    service._connection_lookup = changing_lookup
    with pytest.raises(VerificationNotPossibleError) as error:
        asyncio.run(service.verify_new_purchase(ref, None, "Paneer Roll"))
    assert error.value.code == "SWIGGY_CONNECTION_CHANGED"


# Re-verification never mixes accounts: another account's history (without the original) gives no count.
def test_other_account_cannot_mix_evidence(world_user) -> None:
    world, user = world_user
    (order_id,) = add_purchases(world.account(user), 1)
    original, _ = verify_new(world, user, order_id)
    other_account = FakeSwiggyWorld()  # the student connected a DIFFERENT Swiggy account with 5 such purchases
    add_purchases(other_account.account(user), 5, prefix="7000")  # real order ids are unique across accounts
    result = asyncio.run(other_account.service(user).reverify(original.fingerprint, "rest-1", original.dish))
    assert result.verified_count is None and result.reason == "ORIGINAL_PURCHASE_NOT_ACCESSIBLE"


# If the original order has dropped out of the recent history, the count cannot be recalculated.
def test_original_no_longer_accessible(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    (order_id,) = add_purchases(account, 1)
    original, _ = verify_new(world, user, order_id)
    account.history = [s for s in account.history if s.order_id != order_id]
    add_purchases(account, 3)
    result = asyncio.run(world.service(user).reverify(original.fingerprint, "rest-1", original.dish))
    assert result.verified_count is None and result.reason == "ORIGINAL_PURCHASE_NOT_ACCESSIBLE"


# Re-verifying several times gives the same count (it is recalculated, never added up).
def test_repeated_verification_does_not_inflate(world_user) -> None:
    world, user = world_user
    first, _ = add_purchases(world.account(user), 2)
    original, _ = verify_new(world, user, first)
    counts = [asyncio.run(world.service(user).reverify(original.fingerprint, "rest-1", original.dish)).verified_count
              for _ in range(3)]
    assert counts == [2, 2, 2]


# A pending purchase becomes repeat-verified after more purchases appear in the same account.
def test_reverify_reaches_three(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    (first,) = add_purchases(account, 1)
    original, count = verify_new(world, user, first)
    assert count.verified_count == 1
    add_purchases(account, 2)
    result = asyncio.run(world.service(user).reverify(original.fingerprint, "rest-1", original.dish))
    assert result.verified_count == 3 and result.reason == "REPEAT_VERIFIED"


# A Swiggy timeout is passed on as an error (never turned into a count).
def test_provider_timeout_is_not_a_count(world_user) -> None:
    world, user = world_user
    (order_id,) = add_purchases(world.account(user), 1)
    ref = world.ref(user, order_id)
    world.account(user).error = SwiggyTimeoutError("slow")
    with pytest.raises(SwiggyTimeoutError):
        asyncio.run(world.service(user).verify_new_purchase(ref, None, "Paneer Roll"))


# One verification run has an overall time limit.
def test_overall_time_limit(world_user, monkeypatch) -> None:
    world, user = world_user
    (order_id,) = add_purchases(world.account(user), 1)
    ref = world.ref(user, order_id)
    world.account(user).delay = 0.2
    monkeypatch.setattr(repeat_module, "VERIFICATION_TIME_LIMIT_SECONDS", 0.05)
    with pytest.raises(SwiggyTimeoutError):
        asyncio.run(world.service(user).verify_new_purchase(ref, None, "Paneer Roll"))


# Swiggy calls are bounded: history uses the documented maximum of 15, details are capped.
def test_calls_are_bounded(world_user) -> None:
    world, user = world_user
    account = world.account(user)
    order_ids = add_purchases(account, 20)
    service = RepeatPurchaseService(account, user, world.lookup, world.store, SECRET, max_detail_lookups=5)
    asyncio.run(service.verify_new_purchase(world.ref(user, order_ids[-1]), None, "Paneer Roll"))
    assert account.history_limits == [15]
    assert len(account.requested_ids()) == 5


# Mock purchases never count towards Repeat-3.
def test_mock_purchases_never_count() -> None:
    store = OrderReferenceStore()
    user = uuid.uuid4()
    (ref,) = store.issue(user, None, ["mock-order-1"])
    service = RepeatPurchaseService(MockSwiggyAdapter(), user, lambda _uid: None, store, SECRET)
    original, count = asyncio.run(service.verify_new_purchase(ref, None, "Mock Chicken Biryani"))
    assert original.data_source == "mock" and count.verified_count == 0 and count.reason == "MOCK_DATA_NOT_VERIFIABLE"


# ---------- building blocks ----------


# Name normalization: Unicode form, case and spaces only.
def test_normalize_dish_name() -> None:
    assert normalize_dish_name("  Paneer\t  ROLL ") == "paneer roll"
    assert normalize_dish_name("Ｐａｎｅｅｒ Roll") == "paneer roll"
    assert normalize_dish_name("Paneer Roll (Large)") != normalize_dish_name("Paneer Roll")


# match_dish refuses conflicting ids and reports the method used.
def test_match_dish_rules() -> None:
    by_name = DishIdentity(None, "paneer roll")
    assert match_dish([item()], by_name) == "normalized_name"
    assert match_dish([item(), item()], by_name) is None  # ambiguous
    by_id = DishIdentity("i1", "paneer roll")
    assert match_dish([item(item_id="i1")], by_id) == "item_id"
    assert match_dish([item(item_id="i2")], by_id) is None
    assert match_dish([item(name="A", item_id="i1"), item(name="B", item_id="i1")], by_id) is None  # conflicting


# select_dish works by item id or by exact name.
def test_select_dish() -> None:
    items = [item("Paneer Roll", item_id="i1"), item("Veg Roll", item_id="i2")]
    assert select_dish(items, "i2", None).name == "Veg Roll"
    assert select_dish(items, None, " paneer  roll").item_id == "i1"


# Fingerprints are HMAC-SHA256: fixed length, per user and order, and never contain the order id.
def test_purchase_fingerprint() -> None:
    user = uuid.uuid4()
    first = purchase_fingerprint(SECRET, user, "900000123")
    assert len(first) == 64 and "900000123" not in first
    assert first == purchase_fingerprint(SECRET, user, "900000123")
    assert first != purchase_fingerprint(SECRET, uuid.uuid4(), "900000123")
    assert first != purchase_fingerprint(SECRET, user, "900000124")
    assert first != purchase_fingerprint("another-secret-" + "y" * 32, user, "900000123")


# Money: explicit rupee amounts become exact paise; unlabelled or unclear amounts are refused.
@pytest.mark.parametrize(
    "text, paise",
    [("₹112", 11200), ("₹1,249.50", 124950), ("Rs. 99", 9900), ("INR 0", 0), ("₹ 18.5", 1850),
     ("112", None), ("₹1.005", None), ("₹-5", None), ("₹10 + ₹5", None), ("", None), (None, None)],
)
def test_labelled_rupees_to_paise(text: str | None, paise: int | None) -> None:
    assert labelled_rupees_to_paise(text) == paise


# Decimal conversion is exact (no float rounding errors).
def test_rupees_to_paise_exact() -> None:
    assert rupees_to_paise(Decimal("0.1")) + rupees_to_paise(Decimal("0.2")) == 30
    assert rupees_to_paise(Decimal("19.99")) == 1999
    with pytest.raises(ValueError):
        rupees_to_paise(Decimal("-1"))


# ---------- strict order identity in the parsers ----------

TEXT = """Order 1001 - Delivered (DELIVERED)
Fixture Kitchen | online
Placed: 2026-01-05 13:10:00
Items (1):
- Paneer Roll x1 - ₹112 | Veg [image: https://media.example.invalid/a.png]
Delivery address: 1001 Example Road
Order total: ₹150
Reorderable: Yes"""


# The text header gives the order identity; prices with "₹" become paise; a per-line price is kept as is.
def test_text_identity_and_paise() -> None:
    parsed = _parse_order_text(TEXT, "1001")
    assert parsed.provider_order_id == "1001" and parsed.identity_confirmed()
    assert parsed.pricing.order_total_paise == 15000 and parsed.pricing.discount_paise is None
    assert parsed.items[0].line_price_paise == 11200


# A different header id is a mismatch; the same number elsewhere in the text is NOT accepted as identity.
def test_text_identity_strict() -> None:
    assert not _parse_order_text(TEXT.replace("Order 1001", "Order 1002"), "1001").identity_confirmed()
    no_header_id = _parse_order_text(TEXT.replace("Order 1001 - ", "Fixture - "), "1001")
    assert no_header_id.provider_order_id is None and not no_header_id.identity_confirmed()  # "1001" is in the address


# JSON details: identity only from the documented order.order_id field, never filled in from the request.
def test_json_identity_strict() -> None:
    adapter = SwiggyFoodAdapter(lambda: None)  # type: ignore[arg-type]
    good = adapter._details_from_raw({"order": {"order_id": 1001, "order_status": "DELIVERED"}}, "1001")
    missing = adapter._details_from_raw({"order": {"order_status": "DELIVERED"}}, "1001")
    other = adapter._details_from_raw({"order": {"order_id": 2002, "order_status": "DELIVERED"}}, "1001")
    assert good.identity_confirmed() and not missing.identity_confirmed() and not other.identity_confirmed()
    assert good.pricing.order_total_paise is None  # bare JSON numbers: units unconfirmed, never converted


# The parser log says only "confirmed / missing / mismatched", never the id.
def test_identity_log_has_no_ids(caplog) -> None:
    adapter = SwiggyFoodAdapter(lambda: None)  # type: ignore[arg-type]
    with caplog.at_level("INFO", logger=adapter_module.logger.name):
        adapter._details_from_raw({"__plain_text__": TEXT.replace("Order 1001", "Order 1002")}, "1001")
    assert "identity=mismatched" in caplog.text and "1001" not in caplog.text and "1002" not in caplog.text
