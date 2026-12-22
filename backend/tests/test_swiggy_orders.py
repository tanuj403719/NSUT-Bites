import asyncio
import time
import uuid
from types import SimpleNamespace
from typing import Any

import pytest

from app.core.config import settings
from app.exceptions.swiggy_exceptions import (
    SwiggyAuthRequiredError,
    SwiggyInvalidResponseError,
    SwiggyOrderReferenceError,
    SwiggyTimeoutError,
    SwiggyToolError,
    SwiggyToolNotAllowedError,
    SwiggyUnavailableError,
)
from app.integrations.swiggy import order_refs as order_refs_module
from app.integrations.swiggy.client import PLAIN_TEXT_KEY, SwiggyMcpClient, _describe_result
from app.integrations.swiggy.connection_manager import connection_manager
from app.integrations.swiggy.mock_adapter import MockSwiggyAdapter
from app.integrations.swiggy.order_models import ProviderOrderDetails
from app.integrations.swiggy.order_refs import OrderReferenceStore, order_reference_store
from app.services.swiggy_order_service import SwiggyOrderService, evaluate_purchase_status
from tests.test_swiggy_connection import (  # noqa: F401  (live_client is a pytest fixture)
    FakeMcp,
    connect_fully,
    live_client,
    make_user,
)
from tests.test_restaurants import client_with_session, fake_session

ORDERS = "/api/v1/swiggy/orders"

# Fictional private values. They are put into fake Swiggy answers so tests can prove they never leak out.
PRIVATE_VALUES = ["SECRET STREET 12", "9999999999", "8888888888", "PRIVATE ROAD 5", "cust-999",
                  "SECRETCODE", "UPI-PAYMENT", "28.123456", "77.654321", "Private Person"]

ADDRESSES = {
    "addresses": [{"id": "addr-1", "addressLine": "SECRET STREET 12", "phoneNumber": "9999999999"}],
    "pagination": {"page": 1, "pageSize": 10, "total": 1, "totalPages": 1, "hasMore": False},
    "resolution": {"defaultAddressId": "addr-1", "resolutionSource": "ranked_saved_address",
                   "needsUserClarification": False, "candidateAddressIds": ["addr-1"]},
}

# Fictional history in the documented shape (NOT wrapped in "data").
HISTORY = {"orders": [
    {"orderId": "1001", "restaurantId": "r1", "restaurantName": "Fixture Kitchen", "orderTotal": "480",
     "orderStatus": "DELIVERED", "orderedItems": "2 x Dal", "orderedTime": "2026-01-05 13:10",
     "isActiveOrder": False, "orderType": "regular",
     "actions": [{"type": "REORDER", "priority": 1, "title": "Reorder", "isEnabled": True}]},
    {"orderId": "1002", "restaurantId": "r2", "restaurantName": "Fixture Cafe", "orderTotal": "0",
     "orderStatus": "CANCELLED", "orderedItems": "1 x Tea", "orderedTime": "2026-01-04 09:00", "isActiveOrder": False},
    {"orderId": "1003", "restaurantId": "r3", "restaurantName": "Fixture Grill", "orderTotal": "300",
     "orderStatus": "SOMETHING_NEW", "orderedItems": "1 x Kebab", "orderedTime": "2026-01-03 21:00", "isActiveOrder": False},
]}


# Builds a fictional order-details answer (with fake private fields mixed in) for a status and optional pricing.
def details_payload(order_id: str, status: str, with_pricing: bool = True) -> dict[str, Any]:
    order: dict[str, Any] = {
        "order_id": int(order_id), "restaurant_id": "r1", "restaurant_name": "Fixture Kitchen",
        "order_status": status, "post_status": status, "order_time": "2026-01-05 13:10",
        "customer_id": "cust-999", "payment_method": "UPI-PAYMENT", "coupon_applied": "SECRETCODE",
        "delivery_address": {"name": "Private Person", "mobile": "8888888888", "address": "PRIVATE ROAD 5",
                             "lat": "28.123456", "lng": "77.654321", "area": "X", "city": "Y", "id": "a"},
        "charges": {"delivery": "20"},
        "order_items": [{"item_id": "i1", "external_item_id": "ext1", "name": "Dal", "quantity": "2",
                         "base_price": "100", "final_price": "190", "total": "190", "subtotal": "200",
                         "packing_charges": "5", "is_veg": "1"}],
    }
    if with_pricing:
        order.update({"item_total": 200, "order_total": 230, "order_discount": 30, "coupon_discount": 30,
                      "order_delivery_charge": 20, "order_tax": 10, "is_coupon_applied": True})
    return {"order": order}


# Makes the fake Swiggy answer the three order tools like the real documented shapes.
def install_order_handlers(statuses: dict[str, str] | None = None, with_pricing: bool = True) -> None:
    status_by_order = statuses or {"1001": "DELIVERED", "1002": "CANCELLED", "1003": "SOMETHING_NEW"}
    FakeMcp.handlers = {
        "get_addresses": ADDRESSES,
        "get_food_orders": HISTORY,
        "get_food_order_details": lambda args: details_payload(args["orderId"], status_by_order[args["orderId"]], with_pricing),
    }


# Lists history (live fake) and returns {provider order id: order_ref} using the order summaries' texts.
def list_refs(client, headers) -> dict[str, str]:
    body = client.get(ORDERS, headers=headers).json()
    by_name = {o["restaurant_name"]: o["order_ref"] for o in body["orders"]}
    return {"1001": by_name["Fixture Kitchen"], "1002": by_name["Fixture Cafe"], "1003": by_name["Fixture Grill"]}


# Checks that none of the fake private values appear in some response text.
def assert_no_private_data(text: str) -> None:
    for value in PRIVATE_VALUES:
        assert value not in text, f"private value leaked: {value[:4]}..."


# ---------- Authentication and connection ----------


# Both order APIs need the NSUT Bites login.
def test_authentication_required(live_client) -> None:
    assert live_client.get(ORDERS).status_code == 401
    assert live_client.get(f"{ORDERS}/anything").status_code == 401


# In live mode a student without a connected Swiggy account is told to connect.
def test_live_requires_connection(live_client, campus) -> None:
    headers, _ = make_user(live_client, campus)
    response = live_client.get(ORDERS, headers=headers)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "SWIGGY_CONNECTION_REQUIRED"
    assert FakeMcp.calls == []


# ---------- Live history and details (fake Swiggy) ----------


# History works: default 5 orders, address id used only to ask Swiggy, nothing private returned.
def test_live_history(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    response = live_client.get(ORDERS, headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data_source"] == "swiggy_live" and body["limit"] == 5 and body["count"] == 3
    assert body["price_units_confirmed"] is False
    assert FakeMcp.arguments[-1] == ("get_food_orders", {"addressId": "addr-1", "orderCount": 5})
    assert [name for name, _ in FakeMcp.arguments].count("get_addresses") == 1
    assert_no_private_data(response.text)
    assert "1001" not in response.text and "1002" not in response.text  # real order ids are never exposed
    assert "actions" not in response.text and "addr-1" not in response.text


# The limit is passed to Swiggy and kept within Swiggy's maximum of 15.
def test_limit_bounds(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    assert live_client.get(ORDERS, params={"limit": 15}, headers=headers).status_code == 200
    assert FakeMcp.arguments[-1][1]["orderCount"] == 15
    assert live_client.get(ORDERS, params={"limit": 16}, headers=headers).status_code == 422
    assert live_client.get(ORDERS, params={"limit": 0}, headers=headers).status_code == 422


# Order history also works when Swiggy wraps the result in "data".
def test_wrapped_history_parsed(live_client, campus) -> None:
    install_order_handlers()
    FakeMcp.handlers["get_food_orders"] = {"data": HISTORY}
    FakeMcp.handlers["get_addresses"] = {"data": ADDRESSES}
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    assert live_client.get(ORDERS, headers=headers).json()["count"] == 3


# A student with no saved address gets a clear message (Swiggy needs one for order history).
def test_no_saved_address(live_client, campus) -> None:
    install_order_handlers()
    FakeMcp.handlers["get_addresses"] = {"addresses": [], "pagination": {"total": 0}, "resolution": {}}
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    assert live_client.get(ORDERS, headers=headers).status_code == 409


# Details of a delivered order: safe fields only, prices as sent, item discount never invented.
def test_live_details_delivered(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    refs = list_refs(live_client, headers)
    response = live_client.get(f"{ORDERS}/{refs['1001']}", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert_no_private_data(response.text)
    assert body["verified_purchase"] is True and body["status_eligible_for_verified_review"] is True
    item = body["items"][0]
    assert (item["item_id"], item["name"], item["quantity"], item["base_price"], item["final_price"]) == ("i1", "Dal", 2, 100.0, 190.0)
    assert not any("discount" in key for key in item)  # the order discount is never placed on one item
    pricing = body["pricing"]
    assert (pricing["order_total"], pricing["order_discount"], pricing["coupon_discount"]) == (230.0, 30.0, 30.0)
    assert pricing["price_units_confirmed"] is False and pricing["price_unit"] == "unconfirmed"
    assert "percent" not in response.text.lower() and "%" not in response.text


# A cancelled order is shown but is not eligible.
def test_cancelled_not_eligible(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    refs = list_refs(live_client, headers)
    body = live_client.get(f"{ORDERS}/{refs['1002']}", headers=headers).json()
    assert body["verified_purchase"] is False and body["status_eligible_for_verified_review"] is False


# An unknown status is never treated as delivered.
def test_unknown_status_not_eligible(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    refs = list_refs(live_client, headers)
    body = live_client.get(f"{ORDERS}/{refs['1003']}", headers=headers).json()
    assert body["verified_purchase"] is False and "not recognised" in body["eligibility_reason"]


# Missing pricing and missing optional fields come back as null, not as made-up numbers.
def test_missing_pricing_handled(live_client, campus) -> None:
    install_order_handlers(with_pricing=False)
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    refs = list_refs(live_client, headers)
    response = live_client.get(f"{ORDERS}/{refs['1001']}", headers=headers)
    assert response.status_code == 200
    pricing = response.json()["pricing"]
    for field in ("item_total", "order_total", "order_discount", "coupon_discount", "delivery_charge", "tax"):
        assert pricing[field] is None


# ---------- Ownership and expiry ----------


# Another student cannot open the first student's reference, and raw Swiggy order ids do not work either.
def test_other_user_cannot_use_reference(live_client, campus) -> None:
    install_order_handlers()
    headers_a, _ = make_user(live_client, campus)
    headers_b, _ = make_user(live_client, campus)
    connect_fully(live_client, headers_a)
    refs = list_refs(live_client, headers_a)
    connect_fully(live_client, headers_b)
    assert live_client.get(f"{ORDERS}/{refs['1001']}", headers=headers_b).status_code == 404
    assert live_client.get(f"{ORDERS}/1001", headers=headers_a).status_code == 404  # real id, never listed as a ref
    assert live_client.get(f"{ORDERS}/{refs['1001']}", headers=headers_a).status_code == 200  # owner still fine


# An expired reference is refused.
def test_expired_reference_rejected(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    ref = list_refs(live_client, headers)["1001"]
    order_reference_store._refs[ref].expires_at = time.monotonic() - 1
    response = live_client.get(f"{ORDERS}/{ref}", headers=headers)
    assert response.status_code == 404 and "expired" in response.json()["detail"].lower()


# Disconnecting wipes the student's references; a new connection cannot reuse old ones.
def test_references_cleared_on_disconnect(live_client, campus) -> None:
    install_order_handlers()
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    ref = list_refs(live_client, headers)["1001"]
    assert order_reference_store.count_for(uuid.UUID(user_id)) == 3
    live_client.delete("/api/v1/swiggy/connection", headers=headers)
    assert order_reference_store.count_for(uuid.UUID(user_id)) == 0
    connect_fully(live_client, headers)
    assert live_client.get(f"{ORDERS}/{ref}", headers=headers).status_code == 404


# When the Swiggy session expires, the references are cleared too.
def test_references_cleared_on_expiry(live_client, campus) -> None:
    install_order_handlers()
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    list_refs(live_client, headers)
    connection_manager._connections[uuid.UUID(user_id)].expires_at = time.monotonic() - 1
    assert live_client.get("/api/v1/swiggy/status", headers=headers).json()["status"] == "expired"
    assert order_reference_store.count_for(uuid.UUID(user_id)) == 0


# The store itself never resolves a reference for the wrong user or connection.
def test_store_binds_user_and_connection() -> None:
    store = OrderReferenceStore()
    user, other, connection = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    (ref,) = store.issue(user, connection, ["42"])
    assert store.resolve(user, connection, ref) == "42"
    for wrong in ((other, connection), (user, uuid.uuid4()), (user, None)):
        with pytest.raises(SwiggyOrderReferenceError):
            store.resolve(*wrong, ref)


# ---------- Mock mode ----------


# Mock history returns the fictional orders, labelled mock, with no Swiggy connection needed.
def test_mock_history_and_details(live_client, campus, monkeypatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "mock")
    headers, _ = make_user(live_client, campus)
    body = live_client.get(ORDERS, params={"limit": 15}, headers=headers).json()
    assert body["data_source"] == "mock" and body["count"] == 4
    statuses = {o["restaurant_name"] + o["order_status"] for o in body["orders"]}
    assert "Mock Pizza CornerCANCELLED" in statuses and "Mock Biryani HouseDELIVERED" in statuses
    delivered_with_discount = live_client.get(f"{ORDERS}/{body['orders'][0]['order_ref']}", headers=headers).json()
    assert delivered_with_discount["pricing"]["order_discount"] == 50.0
    no_discount = live_client.get(f"{ORDERS}/{body['orders'][2]['order_ref']}", headers=headers).json()
    assert no_discount["pricing"]["order_discount"] == 0.0


# Mock purchases are never reported as real verified purchases.
def test_mock_is_never_verified(live_client, campus, monkeypatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "mock")
    headers, _ = make_user(live_client, campus)
    orders = live_client.get(ORDERS, headers=headers).json()["orders"]
    details = live_client.get(f"{ORDERS}/{orders[0]['order_ref']}", headers=headers).json()
    assert details["data_source"] == "mock"
    assert details["status_eligible_for_verified_review"] is True  # the status rule alone says delivered...
    assert details["verified_purchase"] is False  # ...but mock data is never a verified purchase
    assert details["eligibility_reason"].startswith("MOCK DATA")


# In mock mode references are also private to their owner.
def test_mock_references_private(live_client, campus, monkeypatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "mock")
    headers_a, _ = make_user(live_client, campus)
    headers_b, _ = make_user(live_client, campus)
    ref = live_client.get(ORDERS, headers=headers_a).json()["orders"][0]["order_ref"]
    assert live_client.get(f"{ORDERS}/{ref}", headers=headers_b).status_code == 404


# ---------- Verification rule and service ----------


# The status rule: only an exact "delivered" qualifies; cancelled/refunded/active/unknown never do.
@pytest.mark.parametrize(
    "order_status, post_status, expected",
    [
        ("DELIVERED", None, True), ("delivered", "DELIVERED", True), (" Delivered ", None, True),
        ("CANCELLED", "DELIVERED", False), ("REFUNDED", None, False), ("FAILED", None, False),
        ("PREPARING", None, False), ("OUT_FOR_DELIVERY", None, False), ("COMPLETED", None, False),
        ("SOMETHING_NEW", None, False), (None, None, False), ("", "  ", False),
    ],
)
def test_purchase_status_rule(order_status, post_status, expected) -> None:
    assert evaluate_purchase_status(order_status, post_status)[0] is expected


# A stand-in provider that pretends to be live Swiggy, for testing verify_purchase.
class StubLiveAdapter:
    data_source = "swiggy_live"

    # Remembers the single order it will return.
    def __init__(self, status: str | None) -> None:
        self.status = status

    # Not used here.
    async def get_order_history(self, limit: int):
        return []

    # Returns a minimal order with the prepared status; like Swiggy, the answer names the order it describes.
    async def get_order_details(self, order_id: str) -> ProviderOrderDetails:
        return ProviderOrderDetails(order_id=order_id, provider_order_id=order_id, restaurant_id="r1",
                                    restaurant_name="R", order_status=self.status, post_status=None)


# verify_purchase gives a verified snapshot only for a live delivered order owned by the asker.
@pytest.mark.parametrize("status, verified", [("DELIVERED", True), ("CANCELLED", False), ("MYSTERY", False), (None, False)])
def test_verify_purchase_live_snapshot(status, verified) -> None:
    user, connection = uuid.uuid4(), uuid.uuid4()
    store = OrderReferenceStore()
    (ref,) = store.issue(user, connection, ["555"])
    service = SwiggyOrderService(StubLiveAdapter(status), user, lambda _uid: connection, store)
    snapshot = asyncio.run(service.verify_purchase(ref))
    assert snapshot.verified_purchase is verified and snapshot.data_source == "swiggy_live"
    assert "555" not in snapshot.model_dump_json()  # the real order id is not in the snapshot
    other = SwiggyOrderService(StubLiveAdapter(status), uuid.uuid4(), lambda _uid: connection, store)
    with pytest.raises(SwiggyOrderReferenceError):
        asyncio.run(other.verify_purchase(ref))


# verify_purchase on mock data is never "verified".
def test_verify_purchase_mock_never_verified() -> None:
    user = uuid.uuid4()
    store = OrderReferenceStore()
    service = SwiggyOrderService(MockSwiggyAdapter(), user, lambda _uid: None, store)
    history = asyncio.run(service.get_my_orders(5))
    snapshot = asyncio.run(service.verify_purchase(history.orders[0].order_ref))
    assert snapshot.data_source == "mock" and snapshot.status_eligible is True
    assert snapshot.verified_purchase is False and snapshot.reason.startswith("MOCK DATA")


# ---------- Tool restrictions ----------


# Ordering, cart, payment, coupon and address-changing tools stay blocked.
@pytest.mark.parametrize(
    "tool",
    ["place_food_order", "update_food_cart", "flush_food_cart", "apply_food_coupon", "confirm_order",
     "check_payment_status", "get_payment_options", "create_address", "delete_address", "report_error"],
)
def test_ordering_tools_blocked(tool: str) -> None:
    client = SwiggyMcpClient("https://mcp.swiggy.com/food", 5)
    with pytest.raises(SwiggyToolNotAllowedError):
        asyncio.run(client.call_tool(tool, {}))


# The order flow only ever calls the three allowed order-history tools.
def test_order_flow_uses_only_history_tools(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    refs = list_refs(live_client, headers)
    live_client.get(f"{ORDERS}/{refs['1001']}", headers=headers)
    assert {name for name, _ in FakeMcp.arguments} == {"get_addresses", "get_food_orders", "get_food_order_details"}


# ---------- Task 05A bug fix: stable references ----------


# Listing the history twice gives the SAME reference for each order.
def test_repeated_history_gives_same_references(live_client, campus) -> None:
    install_order_handlers()
    headers, user_id = make_user(live_client, campus)
    connect_fully(live_client, headers)
    first = list_refs(live_client, headers)
    second = list_refs(live_client, headers)
    assert first == second
    assert order_reference_store.count_for(uuid.UUID(user_id)) == 3  # no duplicates piled up


# A reference from an earlier listing still opens the order after the history is listed again.
def test_previous_reference_still_works(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    old_ref = list_refs(live_client, headers)["1001"]
    list_refs(live_client, headers)
    assert live_client.get(f"{ORDERS}/{old_ref}", headers=headers).status_code == 200


# After a reference expires, the old one is refused and re-listing issues a new one.
def test_expired_reference_is_replaced(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    old_ref = list_refs(live_client, headers)["1001"]
    order_reference_store._refs[old_ref].expires_at = time.monotonic() - 1
    assert live_client.get(f"{ORDERS}/{old_ref}", headers=headers).status_code == 404
    new_ref = list_refs(live_client, headers)["1001"]
    assert new_ref != old_ref
    assert live_client.get(f"{ORDERS}/{new_ref}", headers=headers).status_code == 200


# Re-listing extends a reference, but never past its hard lifetime limit; then a new one is issued.
def test_reference_lifetime_is_bounded(monkeypatch) -> None:
    store = OrderReferenceStore()
    user, connection = uuid.uuid4(), uuid.uuid4()
    clock = [1000.0]
    monkeypatch.setattr(order_refs_module.time, "monotonic", lambda: clock[0])
    (ref,) = store.issue(user, connection, ["42"])
    clock[0] += order_refs_module.ORDER_REF_TTL_SECONDS - 1
    assert store.issue(user, connection, ["42"]) == [ref]  # still valid: same reference, expiry extended
    clock[0] = 1000.0 + order_refs_module.ORDER_REF_MAX_LIFETIME_SECONDS
    (renewed,) = store.issue(user, connection, ["42"])
    assert renewed != ref
    with pytest.raises(SwiggyOrderReferenceError):
        store.resolve(user, connection, ref)


# The same Swiggy order gets different references for different users and for different connections.
def test_references_differ_per_user_and_connection() -> None:
    store = OrderReferenceStore()
    user, other, connection = uuid.uuid4(), uuid.uuid4(), uuid.uuid4()
    (mine,) = store.issue(user, connection, ["42"])
    (theirs,) = store.issue(other, connection, ["42"])
    (new_connection,) = store.issue(user, uuid.uuid4(), ["42"])
    assert len({mine, theirs, new_connection}) == 3
    with pytest.raises(SwiggyOrderReferenceError):
        store.resolve(other, connection, mine)


# The per-user cap never drops a reference that was just handed out, and drops the oldest first.
def test_cap_never_evicts_returned_references(monkeypatch) -> None:
    monkeypatch.setattr(order_refs_module, "MAX_REFS_PER_USER", 3)
    store = OrderReferenceStore()
    user, connection = uuid.uuid4(), uuid.uuid4()
    (oldest,) = store.issue(user, connection, ["1"])
    latest = store.issue(user, connection, ["2", "3", "4"])
    for ref, order_id in zip(latest, ["2", "3", "4"]):
        assert store.resolve(user, connection, ref) == order_id
    with pytest.raises(SwiggyOrderReferenceError):
        store.resolve(user, connection, oldest)


# ---------- Task 05A bug fix: the real (plain-text) order details format ----------

# Fictional text in the SAME layout the live server returned (labels and line order as observed;
# every value here is made up). Private lines are filled with fake values to prove they are dropped.
OBSERVED_TEXT = """Order 1001 - Delivered (DELIVERED)
Fixture Kitchen | online
Placed: 2026-01-05 13:10:00
Items (2):
- Test Paneer Roll x2 - ₹180 | Veg [image: https://media.example.invalid/IMG/SECRETIMAGE.png]
- Test Chicken Roll x1 - ₹1,150.50 | Non-Veg [image: https://media.example.invalid/IMG/other.png]
Delivery address: PRIVATE ROAD 5, Testville, 8888888888
Order total: ₹1,330
Payment: UPI-PAYMENT
Reorderable: Yes"""


# Makes the fake Swiggy answer order details with plain text, like the real server does.
def install_text_details(text: str = OBSERVED_TEXT) -> None:
    install_order_handlers()
    FakeMcp.handlers["get_food_order_details"] = {PLAIN_TEXT_KEY: text}


# The observed real layout is parsed: status, time, items, total; address/payment/images are dropped.
def test_observed_text_details_parsed(live_client, campus) -> None:
    install_text_details()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    response = live_client.get(f"{ORDERS}/{list_refs(live_client, headers)['1001']}", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert body["data_source"] == "swiggy_live" and body["order_status"] == "Delivered"
    assert body["verified_purchase"] is True and body["ordered_time"] == "2026-01-05 13:10:00"
    items = [(i["name"], i["quantity"], i["final_price"], i["is_veg"]) for i in body["items"]]
    assert items == [("Test Paneer Roll", 2, 180.0, True), ("Test Chicken Roll", 1, 1150.5, False)]
    assert body["pricing"]["order_total"] == 1330.0 and body["pricing"]["order_discount"] is None
    assert_no_private_data(response.text)
    assert "SECRETIMAGE" not in response.text and "image" not in response.text.lower()
    assert "Reorderable" not in response.text and "1001" not in response.text


# A plain-text answer whose status is not a known word is shown, but never treated as delivered.
def test_text_details_unknown_status_not_verified(live_client, campus) -> None:
    install_text_details(OBSERVED_TEXT.replace("Delivered (DELIVERED)", "Mystery (MYSTERY)"))
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    body = live_client.get(f"{ORDERS}/{list_refs(live_client, headers)['1001']}", headers=headers).json()
    assert body["order_status"] is None and body["verified_purchase"] is False


# A cancelled order in the text format is not eligible.
def test_text_details_cancelled_not_verified(live_client, campus) -> None:
    install_text_details(OBSERVED_TEXT.replace("Delivered (DELIVERED)", "Cancelled (CANCELLED)"))
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    body = live_client.get(f"{ORDERS}/{list_refs(live_client, headers)['1001']}", headers=headers).json()
    assert body["order_status"] == "Cancelled" and body["verified_purchase"] is False


# Text with none of the expected parts is a real "unusable response" (502), not invented data.
def test_unrecognised_text_is_bad_gateway(live_client, campus) -> None:
    install_text_details("Something went sideways, please retry later")
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    response = live_client.get(f"{ORDERS}/{list_refs(live_client, headers)['1001']}", headers=headers)
    assert response.status_code == 502


# The client: empty structuredContent + plain text is accepted ONLY for the order-details tool,
# a real Swiggy error (isError) is never parsed as an order, and other tools still need structured data.
def test_client_plain_text_only_for_details_tool() -> None:
    text_block = SimpleNamespace(type="text", text=OBSERVED_TEXT)
    ok = SimpleNamespace(isError=False, structuredContent={}, content=[text_block])
    tools = ("get_food_order_details", "search_restaurants")
    client = client_with_session(fake_session(ok, tools=tools))
    assert asyncio.run(client.call_tool("get_food_order_details", {"orderId": "1"})) == {PLAIN_TEXT_KEY: OBSERVED_TEXT}
    with pytest.raises(SwiggyInvalidResponseError):
        asyncio.run(client_with_session(fake_session(ok, tools=tools)).call_tool("search_restaurants", {}))
    failed = SimpleNamespace(isError=True, structuredContent={}, content=[SimpleNamespace(type="text", text="Order not found")])
    with pytest.raises(SwiggyToolError):
        asyncio.run(client_with_session(fake_session(failed, tools=tools)).call_tool("get_food_order_details", {"orderId": "1"}))


# The debugging description shows labels and layout only, never real values.
def test_result_description_hides_values() -> None:
    result = SimpleNamespace(isError=False, structuredContent={}, content=[SimpleNamespace(type="text", text=OBSERVED_TEXT)])
    description = _describe_result(result)
    assert "empty dict" in description and "Order total: <" in description and "Delivery address: <" in description
    for value in ("1330", "PRIVATE", "8888888888", "UPI", "Paneer", "Fixture", "1001", "SECRETIMAGE"):
        assert value not in description


# ---------- Task 05A bug fix: error mapping ----------


# A wrong reference is a reference problem (404) and Swiggy is never even asked.
def test_invalid_reference_is_not_a_provider_error(live_client, campus) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    list_refs(live_client, headers)
    calls_before = len(FakeMcp.arguments)
    response = live_client.get(f"{ORDERS}/not-a-real-reference", headers=headers)
    assert response.status_code == 404 and "reference" in response.json()["detail"].lower()
    assert len(FakeMcp.arguments) == calls_before


# Makes a fake tool handler that fails with the given error.
def failing_handler(error: Exception):
    # Raises the prepared error instead of answering.
    def handler(arguments: dict[str, Any]) -> dict[str, Any]:
        raise error
    return handler


# Genuine Swiggy failures on order details keep their meaning as HTTP errors (never turned into data).
@pytest.mark.parametrize(
    "error, expected",
    [
        (SwiggyToolError("Swiggy could not complete the request"), 502),
        (SwiggyUnavailableError("Swiggy is unavailable"), 502),
        (SwiggyInvalidResponseError("bad"), 502),
        (SwiggyTimeoutError("slow"), 504),
        (SwiggyAuthRequiredError("expired"), 403),  # the connection is marked expired: student must reconnect
    ],
)
def test_upstream_failures_map_to_http_errors(live_client, campus, error, expected) -> None:
    install_order_handlers()
    headers, _ = make_user(live_client, campus)
    connect_fully(live_client, headers)
    ref = list_refs(live_client, headers)["1001"]
    FakeMcp.handlers["get_food_order_details"] = failing_handler(error)
    assert live_client.get(f"{ORDERS}/{ref}", headers=headers).status_code == expected
