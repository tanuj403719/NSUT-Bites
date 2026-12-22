"""Task 07: simulated Campus Drop menus, per-student baskets and the shared delivery cost estimate.

All data is fictional and rolled back after each test. The service clock is the test clock from
test_campus_drops (the basket service reads the same clock). Nothing here calls Swiggy.
"""

import uuid
from datetime import timedelta

import pytest
from sqlalchemy import select

from app.core.database import Base
from app.integrations.swiggy.client import ALLOWED_TOOLS, SwiggyMcpClient
from app.models import CampusDropBasket, CampusDropMenuItem
from app.services.delivery_cost import share_at_position, split_delivery_fee
from tests.test_campus_drops import (  # noqa: F401  (clock is a fixture used by name)
    DROPS,
    START,
    clock,
    create_drop,
    create_point,
    drop_body,
    operator,
    other_campus,
    student,
)


# The menu, basket and confirm URLs of one drop.
def menu_url(drop_id: str) -> str:
    return f"{DROPS}/{drop_id}/menu"


# The basket URL of one drop.
def basket_url(drop_id: str) -> str:
    return f"{DROPS}/{drop_id}/basket"


# Adds a dish to a drop's simulated menu as an operator and returns its id.
def add_dish(client, op_headers, drop_id: str, name: str, price_paise: int, available: bool = True) -> str:
    body = {"name": name, "price_paise": price_paise, "is_veg": True, "is_available": available}
    response = client.post(menu_url(drop_id), json=body, headers=op_headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


# Saves a basket of (dish id, quantity) pairs for a student and returns the response.
def put_basket(client, headers, drop_id: str, lines: list[tuple[str, int]]):
    body = {"items": [{"menu_item_id": item_id, "quantity": quantity} for item_id, quantity in lines]}
    return client.put(basket_url(drop_id), json=body, headers=headers)


# Confirms a student's basket and returns the response.
def confirm(client, headers, drop_id: str):
    return client.post(f"{basket_url(drop_id)}/confirm", json={"confirm_simulation": True}, headers=headers)


# Registers a student and joins the drop; returns their headers.
def joined_student(client, campus, drop_id: str) -> dict[str, str]:
    headers, _ = student(client, campus)
    assert client.post(f"{DROPS}/{drop_id}/join", headers=headers).status_code == 200
    return headers


# Registers a student who joins, fills a basket and confirms it; returns their headers.
def confirmed_student(client, campus, drop_id: str, dish_id: str, quantity: int = 1) -> dict[str, str]:
    headers = joined_student(client, campus, drop_id)
    assert put_basket(client, headers, drop_id, [(dish_id, quantity)]).status_code == 200
    assert confirm(client, headers, drop_id).status_code == 200
    return headers


# Moves past the cutoff and finalizes the drop as the operator; returns the response JSON.
def finalize(client, clock, op_headers, drop_id: str) -> dict:
    cutoff = START + timedelta(hours=1)  # the default drop's cutoff
    if clock.now <= cutoff:
        clock.now = cutoff + timedelta(minutes=1)
    response = client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers)
    assert response.status_code == 200, response.text
    return response.json()


# An operator, one open drop (target 5, capacity 10, default fee 6000 paise) and a simulated menu.
@pytest.fixture()
def world(client, campus, db_session, clock):
    op_headers = operator(client, campus, db_session)
    point_id = create_point(client, op_headers)
    drop_id = create_drop(client, op_headers, point_id)
    dishes = {
        "roll": add_dish(client, op_headers, drop_id, "Paneer Roll", 8900),
        "biryani": add_dish(client, op_headers, drop_id, "Veg Biryani", 12900),
        "sold_out": add_dish(client, op_headers, drop_id, "Veg Momos", 7900, available=False),
    }
    return op_headers, point_id, drop_id, dishes


# ---------- menu (1-3) ----------


# 1: an operator adds a dish; the backend sets the data source and never calls it a Swiggy price.
def test_operator_creates_menu_item(client, world) -> None:
    op_headers, _, drop_id, _ = world
    response = client.post(menu_url(drop_id), json={"name": "  Chole   Bhature ", "price_paise": 9900}, headers=op_headers)
    assert response.status_code == 201
    dish = response.json()
    assert (dish["name"], dish["price_paise"], dish["is_available"]) == ("Chole Bhature", 9900, True)
    assert dish["data_source"] == "operator_simulated" and dish["is_verified_swiggy_price"] is False
    assert "not a verified Swiggy price" in dish["price_note"]


# 1b: bad dish data is refused: a client-chosen data source, text or decimal prices, negative prices, blank names.
@pytest.mark.parametrize("body", [
    {"name": "Roll", "price_paise": 100, "data_source": "swiggy_live"},
    {"name": "Roll", "price_paise": "8900"},
    {"name": "Roll", "price_paise": 89.5},
    {"name": "Roll", "price_paise": -1},
    {"name": "Roll", "price_paise": 1_000_001},
    {"name": "   ", "price_paise": 100},
    {"name": "Roll", "price_paise": 100, "is_available": "yes"},
])
def test_invalid_menu_item_rejected(client, world, body) -> None:
    op_headers, _, drop_id, _ = world
    assert client.post(menu_url(drop_id), json=body, headers=op_headers).status_code == 422


# 2: a student cannot add dishes to a menu.
def test_student_cannot_create_menu_item(client, campus, world) -> None:
    _, _, drop_id, _ = world
    headers, _ = student(client, campus)
    response = client.post(menu_url(drop_id), json={"name": "Free Food", "price_paise": 0}, headers=headers)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "OPERATOR_REQUIRED"


# 3: another campus cannot see or change this drop's menu or baskets (it looks like "not found").
def test_cross_campus_isolation(client, campus, db_session, world) -> None:
    _, _, drop_id, dishes = world
    elsewhere = other_campus(db_session)
    other_operator = operator(client, elsewhere, db_session)
    other_student, _ = student(client, elsewhere)
    assert client.post(menu_url(drop_id), json={"name": "X", "price_paise": 1}, headers=other_operator).status_code == 404
    assert client.get(menu_url(drop_id), headers=other_student).status_code == 404
    assert client.get(basket_url(drop_id), headers=other_student).status_code == 404
    assert put_basket(client, other_student, drop_id, [(dishes["roll"], 1)]).status_code == 404
    assert confirm(client, other_student, drop_id).status_code == 404
    assert client.delete(basket_url(drop_id), headers=other_student).status_code == 404


# Students see only available dishes; operators also see unavailable ones.
def test_menu_listing(client, campus, world) -> None:
    op_headers, _, drop_id, _ = world
    headers, _ = student(client, campus)
    student_menu = client.get(menu_url(drop_id), headers=headers).json()
    assert [d["name"] for d in student_menu["items"]] == ["Paneer Roll", "Veg Biryani"]
    assert all(d["data_source"] == "operator_simulated" and isinstance(d["price_paise"], int) for d in student_menu["items"])
    operator_menu = client.get(menu_url(drop_id), headers=op_headers).json()
    assert operator_menu["count"] == 3 and operator_menu["items"][2]["is_available"] is False


# ---------- baskets (4-12) ----------


# 4 + 10: a joined student creates a basket; names, prices and the subtotal come from the server.
def test_joined_student_creates_basket(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    headers = joined_student(client, campus, drop_id)
    response = put_basket(client, headers, drop_id, [(dishes["roll"], 2), (dishes["biryani"], 1)])
    assert response.status_code == 200
    basket = response.json()
    assert basket["status"] == "draft" and basket["item_count"] == 3
    assert [(i["item_name"], i["quantity"], i["unit_price_paise"], i["line_total_paise"]) for i in basket["items"]] == [
        ("Paneer Roll", 2, 8900, 17800), ("Veg Biryani", 1, 12900, 12900)]
    assert basket["food_subtotal_paise"] == 30700  # 2 x 8900 + 12900
    assert basket["estimate_status"] == "none" and basket["estimated_delivery_share_paise"] is None
    assert basket["is_simulated"] is True and "not a checkout price" in basket["charges_note"]
    assert client.get(basket_url(drop_id), headers=headers).json()["food_subtotal_paise"] == 30700


# 5: a student who never joined (or has left) cannot create a basket.
def test_basket_rejected_for_nonparticipants(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    outsider, _ = student(client, campus)
    response = put_basket(client, outsider, drop_id, [(dishes["roll"], 1)])
    assert response.status_code == 409 and response.json()["detail"]["code"] == "NOT_JOINED"
    leaver = joined_student(client, campus, drop_id)
    client.post(f"{DROPS}/{drop_id}/leave", headers=leaver)
    assert put_basket(client, leaver, drop_id, [(dishes["roll"], 1)]).json()["detail"]["code"] == "NOT_JOINED"
    assert client.get(basket_url(drop_id), headers=outsider).json()["status"] == "not_created"


# 6: a dish from another drop (or an unknown id) cannot be put in this drop's basket.
def test_menu_item_from_another_drop_rejected(client, campus, world) -> None:
    op_headers, point_id, drop_id, _ = world
    other_drop = create_drop(client, op_headers, point_id, restaurant_id="demo-rest-2")
    foreign_dish = add_dish(client, op_headers, other_drop, "Other Restaurant Dish", 5000)
    headers = joined_student(client, campus, drop_id)
    for dish_id in (foreign_dish, str(uuid.uuid4())):
        response = put_basket(client, headers, drop_id, [(dish_id, 1)])
        assert response.status_code == 422 and response.json()["detail"]["code"] == "MENU_ITEM_NOT_IN_THIS_DROP"


# 7: quantities must be whole numbers from 1 to 10; a dish may appear once; at most 20 lines.
@pytest.mark.parametrize("quantity", [0, -1, 11, "2", 1.5, None])
def test_invalid_quantities_rejected(client, campus, world, quantity) -> None:
    _, _, drop_id, dishes = world
    headers = joined_student(client, campus, drop_id)
    body = {"items": [{"menu_item_id": dishes["roll"], "quantity": quantity}]}
    assert client.put(basket_url(drop_id), json=body, headers=headers).status_code == 422


# 7b: duplicate dishes and too many lines are refused.
def test_duplicate_or_too_many_lines_rejected(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    headers = joined_student(client, campus, drop_id)
    assert put_basket(client, headers, drop_id, [(dishes["roll"], 1), (dishes["roll"], 2)]).status_code == 422
    too_many = [(str(uuid.uuid4()), 1) for _ in range(21)]
    assert put_basket(client, headers, drop_id, too_many).status_code == 422


# 8: unavailable dishes cannot be selected.
def test_unavailable_items_rejected(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    headers = joined_student(client, campus, drop_id)
    response = put_basket(client, headers, drop_id, [(dishes["roll"], 1), (dishes["sold_out"], 1)])
    assert response.status_code == 409 and response.json()["detail"]["code"] == "MENU_ITEM_UNAVAILABLE"
    assert client.get(basket_url(drop_id), headers=headers).json()["status"] == "not_created"


# 9: prices, totals or statuses sent by the client are refused; stored prices always come from the menu.
@pytest.mark.parametrize("extra", [
    {"unit_price_paise": 1}, {"price_paise": 1}, {"line_total_paise": 1}, {"item_name": "Cheap"},
])
def test_forged_client_prices_rejected(client, campus, world, extra) -> None:
    _, _, drop_id, dishes = world
    headers = joined_student(client, campus, drop_id)
    body = {"items": [{"menu_item_id": dishes["roll"], "quantity": 1, **extra}]}
    response = client.put(basket_url(drop_id), json=body, headers=headers)
    assert response.status_code == 422
    for top_level in ({"food_subtotal_paise": 1}, {"status": "finalized"}, {"estimated_total_paise": 1}):
        body = {"items": [{"menu_item_id": dishes["roll"], "quantity": 1}], **top_level}
        assert client.put(basket_url(drop_id), json=body, headers=headers).status_code == 422
    saved = put_basket(client, headers, drop_id, [(dishes["roll"], 1)]).json()
    assert saved["items"][0]["unit_price_paise"] == 8900


# 11: a new PUT replaces the whole basket; an empty list empties it; DELETE removes it (safe to repeat).
def test_basket_replacement_and_removal(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    headers = joined_student(client, campus, drop_id)
    put_basket(client, headers, drop_id, [(dishes["roll"], 2)])
    replaced = put_basket(client, headers, drop_id, [(dishes["biryani"], 3)]).json()
    assert [(i["item_name"], i["quantity"]) for i in replaced["items"]] == [("Veg Biryani", 3)]
    assert replaced["food_subtotal_paise"] == 38700
    emptied = put_basket(client, headers, drop_id, []).json()
    assert emptied["status"] == "draft" and emptied["items"] == [] and emptied["food_subtotal_paise"] == 0
    removed = client.delete(basket_url(drop_id), headers=headers)
    assert removed.status_code == 200 and removed.json()["status"] == "not_created"
    again = client.delete(basket_url(drop_id), headers=headers).json()
    assert again["status"] == "not_created" and "Nothing changed" in again["message"]


# 12: every student only ever sees and changes their OWN basket.
def test_other_students_cannot_access_baskets(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    owner = joined_student(client, campus, drop_id)
    put_basket(client, owner, drop_id, [(dishes["roll"], 2)])
    other = joined_student(client, campus, drop_id)
    assert client.get(basket_url(drop_id), headers=other).json()["status"] == "not_created"
    assert client.delete(basket_url(drop_id), headers=other).json()["status"] == "not_created"
    assert confirm(client, other, drop_id).json()["detail"]["code"] == "BASKET_EMPTY"
    mine = client.get(basket_url(drop_id), headers=owner).json()
    assert mine["status"] == "draft" and mine["food_subtotal_paise"] == 17800


# ---------- confirmation (13-17) ----------


# 13 + 20 (provisional): a non-empty basket can be confirmed; alone, it carries the whole provisional fee.
def test_confirm_nonempty_basket(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    headers = joined_student(client, campus, drop_id)
    put_basket(client, headers, drop_id, [(dishes["roll"], 1)])
    basket = confirm(client, headers, drop_id).json()
    assert basket["status"] == "confirmed" and basket["confirmed_at"] is not None
    assert basket["estimate_status"] == "provisional" and basket["confirmed_participant_count"] == 1
    assert (basket["estimated_delivery_share_paise"], basket["estimated_total_paise"]) == (6000, 14900)
    assert basket["included_in_delivery_split"] is True


# 14: empty baskets (or none at all) cannot be confirmed; the agreement must be exactly true.
def test_empty_basket_confirmation_rejected(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    headers = joined_student(client, campus, drop_id)
    assert confirm(client, headers, drop_id).json()["detail"]["code"] == "BASKET_EMPTY"
    put_basket(client, headers, drop_id, [])
    response = confirm(client, headers, drop_id)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "BASKET_EMPTY"
    put_basket(client, headers, drop_id, [(dishes["roll"], 1)])
    for body in ({"confirm_simulation": False}, {}, {"confirm_simulation": "true"},
                 {"confirm_simulation": True, "pay_now": True}):
        assert client.post(f"{basket_url(drop_id)}/confirm", json=body, headers=headers).status_code == 422


# 15: confirming twice is safe and changes nothing.
def test_duplicate_confirmation_is_safe(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    headers = confirmed_student(client, campus, drop_id, dishes["roll"])
    first = client.get(basket_url(drop_id), headers=headers).json()
    again = confirm(client, headers, drop_id)
    assert again.status_code == 200 and "Nothing changed" in again.json()["message"]
    assert again.json()["confirmed_at"] == first["confirmed_at"] and again.json()["confirmed_participant_count"] == 1


# 16: a real edit makes a confirmed basket a draft again; saving the same basket again changes nothing.
def test_editing_invalidates_confirmation(client, campus, world) -> None:
    _, _, drop_id, dishes = world
    headers = confirmed_student(client, campus, drop_id, dishes["roll"])
    same = put_basket(client, headers, drop_id, [(dishes["roll"], 1)]).json()
    assert same["status"] == "confirmed" and "Nothing changed" in same["message"]
    edited = put_basket(client, headers, drop_id, [(dishes["roll"], 2)]).json()
    assert edited["status"] == "draft" and edited["estimate_status"] == "none"
    assert edited["confirmed_participant_count"] == 0 and "draft again" in edited["message"]


# 17: after the cutoff no basket can be changed, confirmed or removed, and no dish can be added.
def test_basket_changes_after_cutoff_rejected(client, campus, world, clock) -> None:
    op_headers, _, drop_id, dishes = world
    headers = joined_student(client, campus, drop_id)
    put_basket(client, headers, drop_id, [(dishes["roll"], 1)])
    clock.advance(hours=1)  # exactly the cutoff
    for response in (put_basket(client, headers, drop_id, [(dishes["roll"], 2)]),
                     confirm(client, headers, drop_id),
                     client.delete(basket_url(drop_id), headers=headers)):
        assert response.status_code == 409 and response.json()["detail"]["code"] == "BOOKING_CUTOFF_PASSED"
    late_dish = client.post(menu_url(drop_id), json={"name": "Late", "price_paise": 1}, headers=op_headers)
    assert late_dish.status_code == 409 and late_dish.json()["detail"]["code"] == "MENU_CLOSED"
    basket = client.get(basket_url(drop_id), headers=headers).json()
    assert basket["status"] == "draft" and basket["can_edit"] is False and "Booking is closed" in basket["message"]


# ---------- who is counted (18-21, 25) ----------


# 18: a student who leaves is no longer counted; their basket goes back to draft and gets no bill.
def test_students_who_leave_are_excluded(client, campus, world, clock) -> None:
    op_headers, _, drop_id, dishes = world
    stayer = confirmed_student(client, campus, drop_id, dishes["roll"])
    leaver = confirmed_student(client, campus, drop_id, dishes["biryani"])
    assert client.get(basket_url(drop_id), headers=stayer).json()["estimated_delivery_share_paise"] == 3000
    client.post(f"{DROPS}/{drop_id}/leave", headers=leaver)
    assert client.get(basket_url(drop_id), headers=stayer).json()["estimated_delivery_share_paise"] == 6000
    left_view = client.get(basket_url(drop_id), headers=leaver).json()
    assert left_view["status"] == "draft" and left_view["included_in_delivery_split"] is False
    drop = finalize(client, clock, op_headers, drop_id)
    assert drop["finalized_basket_count"] == 1
    assert client.get(basket_url(drop_id), headers=leaver).json()["estimated_total_paise"] is None


# 19: unconfirmed (draft) baskets are not counted and never get a simulated bill.
def test_unconfirmed_baskets_are_excluded(client, campus, world, clock, db_session) -> None:
    op_headers, _, drop_id, dishes = world
    confirmed = confirmed_student(client, campus, drop_id, dishes["roll"])
    drafter = joined_student(client, campus, drop_id)
    put_basket(client, drafter, drop_id, [(dishes["biryani"], 1)])
    drop = finalize(client, clock, op_headers, drop_id)
    assert drop["status"] == "locked" and drop["finalized_basket_count"] == 1
    assert client.get(basket_url(drop_id), headers=confirmed).json()["estimated_delivery_share_paise"] == 6000
    draft = client.get(basket_url(drop_id), headers=drafter).json()
    assert draft["status"] == "draft" and draft["estimated_total_paise"] is None
    assert "not confirmed in time" in draft["message"]
    stored = db_session.scalars(select(CampusDropBasket).where(CampusDropBasket.status == "draft")).all()
    assert all(b.delivery_share_paise is None and b.estimated_total_paise is None for b in stored)


# 20: even ONE confirmed basket goes ahead and carries the whole hypothetical fee.
def test_one_confirmed_basket_proceeds(client, campus, world, clock) -> None:
    op_headers, _, drop_id, dishes = world
    headers = confirmed_student(client, campus, drop_id, dishes["biryani"], quantity=2)
    drop = finalize(client, clock, op_headers, drop_id)
    assert drop["status"] == "locked" and drop["finalized_basket_count"] == 1
    assert "1 confirmed basket(s) received a frozen simulated bill" in drop["message"]
    bill = client.get(basket_url(drop_id), headers=headers).json()
    assert bill["status"] == "finalized" and bill["estimate_status"] == "finalized"
    assert (bill["food_subtotal_paise"], bill["estimated_delivery_share_paise"], bill["estimated_total_paise"]) == (
        25800, 6000, 31800)


# 21: a group below its target (2 of 5) still goes ahead; it is never cancelled for low demand.
def test_group_below_target_proceeds(client, campus, world, clock) -> None:
    op_headers, _, drop_id, dishes = world
    for _ in range(2):
        confirmed_student(client, campus, drop_id, dishes["roll"])
    drop = finalize(client, clock, op_headers, drop_id)
    assert drop["status"] == "locked" and drop["target_reached"] is False and drop["finalized_basket_count"] == 2
    assert "still goes ahead" in drop["message"]


# 25: participants but no confirmed basket -> locked, 0 finalized baskets, no bills; nobody -> closed_empty with 0.
def test_zero_eligible_baskets(client, campus, world, clock, db_session) -> None:
    op_headers, point_id, drop_id, dishes = world
    drafter = joined_student(client, campus, drop_id)
    put_basket(client, drafter, drop_id, [(dishes["roll"], 1)])
    assert client.get(basket_url(drop_id), headers=drafter).json()["estimated_delivery_share_paise"] is None
    empty_drop = create_drop(client, op_headers, point_id, restaurant_id="demo-rest-empty")
    drop = finalize(client, clock, op_headers, drop_id)
    assert drop["status"] == "locked" and drop["finalized_basket_count"] == 0
    assert "0 finalized baskets" in drop["message"]
    assert db_session.scalars(select(CampusDropBasket).where(CampusDropBasket.status == "finalized")).all() == []
    closed = client.post(f"{DROPS}/{empty_drop}/finalize", headers=op_headers).json()
    assert closed["status"] == "closed_empty" and closed["finalized_basket_count"] == 0


# ---------- delivery split (22-24) ----------


# 22: two confirmed baskets share 6000 paise -> 3000 each.
def test_delivery_split_two_students(client, campus, world, clock) -> None:
    op_headers, _, drop_id, dishes = world
    students = [confirmed_student(client, campus, drop_id, dishes["roll"]) for _ in range(2)]
    finalize(client, clock, op_headers, drop_id)
    shares = [client.get(basket_url(drop_id), headers=h).json()["estimated_delivery_share_paise"] for h in students]
    assert shares == [3000, 3000]


# 23: three confirmed baskets share 6000 paise -> 2000 each; each total is food + share.
def test_delivery_split_three_students(client, campus, world, clock) -> None:
    op_headers, _, drop_id, dishes = world
    students = [confirmed_student(client, campus, drop_id, dishes["roll"], quantity=q) for q in (1, 2, 3)]
    finalize(client, clock, op_headers, drop_id)
    bills = [client.get(basket_url(drop_id), headers=h).json() for h in students]
    assert [b["estimated_delivery_share_paise"] for b in bills] == [2000, 2000, 2000]
    assert [b["estimated_total_paise"] for b in bills] == [10900, 19800, 28700]
    assert all(b["confirmed_participant_count"] == 3 for b in bills)


# 24: seven baskets share 6000 paise exactly: 858 for the earliest confirmation, 857 for the other six.
def test_exact_paise_allocation_with_rounding(client, campus, world, clock) -> None:
    op_headers, _, drop_id, dishes = world
    students = []
    for _ in range(7):
        students.append(confirmed_student(client, campus, drop_id, dishes["roll"]))
        clock.advance(seconds=1)  # distinct confirmation times -> a clear order
    finalize(client, clock, op_headers, drop_id)
    shares = [client.get(basket_url(drop_id), headers=h).json()["estimated_delivery_share_paise"] for h in students]
    assert shares == [858, 857, 857, 857, 857, 857, 857] and sum(shares) == 6000


# 24b: the split function always adds up exactly and never differs by more than 1 paisa.
@pytest.mark.parametrize("fee", [0, 1, 99, 100, 6000, 6001, 9999, 100_000])
@pytest.mark.parametrize("count", [1, 2, 3, 6, 7, 11, 50, 100])
def test_split_delivery_fee_is_exact(fee: int, count: int) -> None:
    shares = split_delivery_fee(fee, count)
    assert len(shares) == count and sum(shares) == fee and max(shares) - min(shares) <= 1
    assert shares == sorted(shares, reverse=True)  # the leftover paise go to the first baskets
    assert [share_at_position(fee, count, i) for i in range(count)] == shares


# 24c: no baskets -> no shares; bad inputs are refused.
def test_split_delivery_fee_edge_cases() -> None:
    assert split_delivery_fee(6000, 0) == []
    assert split_delivery_fee(100, 3) == [34, 33, 33]
    for bad in ((-1, 2), (100, -1)):
        with pytest.raises(ValueError):
            split_delivery_fee(*bad)
    with pytest.raises(ValueError):
        share_at_position(100, 2, 2)


# An operator may set the hypothetical fee per drop; the default is 6000 paise; bad values are refused.
def test_delivery_fee_on_drop_creation(client, world) -> None:
    op_headers, point_id, drop_id, _ = world
    assert client.get(f"{DROPS}/{drop_id}", headers=op_headers).json()["estimated_delivery_fee_paise"] == 6000
    custom = client.post(DROPS, json=drop_body(point_id, restaurant_id="r-fee", estimated_delivery_fee_paise=4500),
                         headers=op_headers).json()
    assert custom["estimated_delivery_fee_paise"] == 4500 and custom["finalized_basket_count"] is None
    assert "not a Swiggy quote" in custom["delivery_fee_note"]
    for bad in (-1, "6000", 60.5, 100_001):
        body = drop_body(point_id, restaurant_id="r-bad", estimated_delivery_fee_paise=bad)
        assert client.post(DROPS, json=body, headers=op_headers).status_code == 422


# ---------- freezing (26-27) ----------


# 26: finalized bills are frozen: later menu price changes do not change saved lines or totals.
def test_finalization_freezes_basket_prices(client, campus, world, clock, db_session) -> None:
    op_headers, _, drop_id, dishes = world
    headers = confirmed_student(client, campus, drop_id, dishes["roll"], quantity=2)
    finalize(client, clock, op_headers, drop_id)
    before = client.get(basket_url(drop_id), headers=headers).json()
    db_session.get(CampusDropMenuItem, uuid.UUID(dishes["roll"])).price_paise = 1  # a later menu change
    db_session.commit()
    after = client.get(basket_url(drop_id), headers=headers).json()
    assert after == before
    assert (after["items"][0]["unit_price_paise"], after["food_subtotal_paise"], after["estimated_total_paise"]) == (
        8900, 17800, 23800)


# 27: finalizing again does not recreate or change any bill.
def test_repeated_finalization_is_idempotent(client, campus, world, clock) -> None:
    op_headers, _, drop_id, dishes = world
    students = [confirmed_student(client, campus, drop_id, dishes["roll"]) for _ in range(3)]
    first = finalize(client, clock, op_headers, drop_id)
    bills_before = [client.get(basket_url(drop_id), headers=h).json() for h in students]
    clock.advance(minutes=5)
    again = client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers).json()
    assert "already finalized" in again["message"]
    assert again["finalized_basket_count"] == first["finalized_basket_count"] == 3
    assert [client.get(basket_url(drop_id), headers=h).json() for h in students] == bills_before


# A drop cancelled after locking shows no bill to its students (the frozen rows are kept, not shown as owed).
def test_cancelled_drop_shows_no_bill(client, campus, world, clock) -> None:
    op_headers, _, drop_id, dishes = world
    headers = confirmed_student(client, campus, drop_id, dishes["roll"])
    finalize(client, clock, op_headers, drop_id)
    client.post(f"{DROPS}/{drop_id}/cancel", json={"reason": "Pickup point closed for maintenance"}, headers=op_headers)
    basket = client.get(basket_url(drop_id), headers=headers).json()
    assert basket["estimate_status"] == "none" and basket["estimated_total_paise"] is None
    assert "cancelled" in basket["message"]


# ---------- 29: no Swiggy order, cart or payment ----------


# 29: the whole basket flow runs without any Swiggy call; the tool allow-list is unchanged; no order/payment tables.
def test_no_swiggy_orders_or_payments(client, campus, world, clock, monkeypatch) -> None:
    # Fails the test if anything tries to open a Swiggy MCP connection or call a tool.
    def forbidden(*args, **kwargs):
        raise AssertionError("Swiggy must not be called by the basket simulation")

    monkeypatch.setattr(SwiggyMcpClient, "__aenter__", forbidden)
    monkeypatch.setattr(SwiggyMcpClient, "call_tool", forbidden)
    op_headers, _, drop_id, dishes = world
    headers = confirmed_student(client, campus, drop_id, dishes["roll"])
    assert finalize(client, clock, op_headers, drop_id)["status"] == "locked"
    assert client.get(basket_url(drop_id), headers=headers).json()["is_simulated"] is True
    assert ALLOWED_TOOLS == {"search_restaurants", "get_restaurant_menu", "search_menu",
                             "get_addresses", "get_food_orders", "get_food_order_details"}
    assert not any(word in table for table in Base.metadata.tables for word in ("payment", "wallet", "order", "cart"))
