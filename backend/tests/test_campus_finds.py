"""Campus Finds API tests. Swiggy is replaced by fictional stub accounts; the database is real (rolled back)."""

import asyncio
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi import Depends
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.core.database import Base
from app.dependencies.auth import get_current_user
from app.dependencies.campus_find import get_repeat_purchase_service
from app.exceptions.campus_find_exceptions import DuplicateCampusFindError
from app.exceptions.swiggy_exceptions import SwiggyTimeoutError
from app.integrations.swiggy.client import ALLOWED_TOOLS
from app.main import app
from app.models import Campus, CampusFind, User
from app.repositories.campus_find_repository import CampusFindRepository
from app.repositories.campus_find_vote_repository import CampusFindVoteRepository
from app.schemas.campus_find_schema import CampusFindCreate
from app.services.campus_find_service import CampusFindService
from app.services.repeat_purchase_service import RepeatPurchaseService
from tests.order_fakes import FakeSwiggyWorld, add_purchases, details, item, summary
from tests.test_swiggy_connection import make_user

FINDS = "/api/v1/campus-finds"


# A fake Swiggy world wired into the API (every student gets their own pretend account), no cooldown.
@pytest.fixture()
def world(client, monkeypatch) -> FakeSwiggyWorld:
    fake = FakeSwiggyWorld()
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "live")
    monkeypatch.setattr(settings, "CAMPUS_FIND_VERIFY_COOLDOWN_SECONDS", 0)

    # Gives the logged-in student a Repeat-3 checker that uses their pretend Swiggy account.
    def repeat_service_for(current_user: User = Depends(get_current_user)) -> RepeatPurchaseService:
        return fake.service(current_user.id)

    app.dependency_overrides[get_repeat_purchase_service] = repeat_service_for
    return fake


# Registers a student on a campus; returns (headers, user id).
def student(client, campus: Campus) -> tuple[dict[str, str], uuid.UUID]:
    headers, user_id = make_user(client, campus)
    return headers, uuid.UUID(user_id)


# Sends a create request with sensible defaults; any field can be overridden or removed (value None).
def create(client, headers, ref: str, **fields):
    body = {"order_ref": ref, "dish_name": "Paneer Roll", "rating": 5, "review": "Great value.", "share_confirmed": True}
    body.update(fields)
    return client.post(FINDS, json={k: v for k, v in body.items() if v is not None}, headers=headers)


# A student with "purchases" orders of the same dish who creates a review of the newest one.
def review_after(client, campus, world, purchases: int, **fields):
    headers, user = student(client, campus)
    order_ids = add_purchases(world.account(user), purchases)
    return headers, user, create(client, headers, world.ref(user, order_ids[-1]), **fields)


# Adds a published, repeat-verified post straight into the database (for feed filter and sort tests).
def published_post(db_session, user_id, campus_id, dish: str, price: int | None, rating: int = 4,
                   total: int = 30000, minutes_ago: int = 0) -> CampusFind:
    post = CampusFind(
        user_id=user_id, campus_id=campus_id, purchase_fingerprint="f" * 64, restaurant_id="rest-1",
        restaurant_name="Fixture Kitchen", dish_name=dish, normalized_dish_name=dish.lower(), quantity=1,
        items=[{"dish_name": dish, "quantity": 1, "is_veg": True}], order_total_paise=total,
        item_price_paise=price, rating=rating, review="Tasty", status="published", verified_purchase=True,
        verified_purchase_count=3, required_purchase_count=3, repeat_purchase_verified=True,
        data_source="swiggy_live", verified_at=datetime.now(timezone.utc),
        published_at=datetime.now(timezone.utc) - timedelta(minutes=minutes_ago),
    )
    db_session.add(post)
    db_session.flush()
    return post


# ---------- creation and Repeat-3 states ----------


# 1, 2 purchases -> pending with that count; 3 -> published at once. Positive and negative ratings alike.
@pytest.mark.parametrize("rating", [5, 1])
@pytest.mark.parametrize("purchases, status", [(1, "pending"), (2, "pending"), (3, "published")])
def test_create_with_repeat_count(client, campus, world, purchases, status, rating) -> None:
    _, _, response = review_after(client, campus, world, purchases, rating=rating)
    assert response.status_code == 201
    body = response.json()
    assert body["status"] == status and body["verified_purchase"] is True
    assert body["verified_purchase_count"] == purchases and body["required_purchase_count"] == 3
    assert body["repeat_purchase_verified"] is (purchases >= 3)
    assert (body["published_at"] is not None) is (purchases >= 3)
    assert body["dish_name"] == "Paneer Roll" and body["verification_method"] == "normalized_name"


# A pending review becomes published after re-verification finds 3 purchases.
def test_pending_review_published_after_verify(client, campus, world) -> None:
    headers, user, response = review_after(client, campus, world, 1)
    find_id = response.json()["id"]
    add_purchases(world.account(user), 2)
    verified = client.post(f"{FINDS}/{find_id}/verify", headers=headers)
    assert verified.status_code == 200
    body = verified.json()
    assert (body["status"], body["verified_purchase_count"], body["repeat_purchase_verified"]) == ("published", 3, True)
    assert body["message"] == "Repeat purchase verification completed."
    other_headers, _ = student(client, campus)
    assert [p["id"] for p in client.get(FINDS, headers=other_headers).json()["items"]] == [find_id]


# Verifying again does not inflate the count; a published review is returned as is, without calling Swiggy.
def test_repeated_verification(client, campus, world) -> None:
    headers, user, response = review_after(client, campus, world, 2)
    find_id = response.json()["id"]
    for _ in range(3):
        assert client.post(f"{FINDS}/{find_id}/verify", headers=headers).json()["verified_purchase_count"] == 2
    add_purchases(world.account(user), 1)
    assert client.post(f"{FINDS}/{find_id}/verify", headers=headers).json()["status"] == "published"
    calls_before = len(world.account(user).detail_calls)
    again = client.post(f"{FINDS}/{find_id}/verify", headers=headers).json()
    assert again["status"] == "published" and "already published" in again["message"]
    assert len(world.account(user).detail_calls) == calls_before


# Manual re-verification has a cooldown (429 with Retry-After).
def test_verification_cooldown(client, campus, world, monkeypatch) -> None:
    monkeypatch.setattr(settings, "CAMPUS_FIND_VERIFY_COOLDOWN_SECONDS", 60)
    headers, _, response = review_after(client, campus, world, 1)
    blocked = client.post(f"{FINDS}/{response.json()['id']}/verify", headers=headers)
    assert blocked.status_code == 429 and int(blocked.headers["Retry-After"]) > 0
    assert blocked.json()["detail"]["code"] == "VERIFICATION_COOLDOWN"


# A Swiggy timeout keeps the review pending, keeps its count, and stores a clear reason.
def test_provider_timeout_keeps_pending(client, campus, world) -> None:
    headers, user, response = review_after(client, campus, world, 2)
    world.account(user).error = SwiggyTimeoutError("slow")
    assert client.post(f"{FINDS}/{response.json()['id']}/verify", headers=headers).status_code == 504
    mine = client.get(f"{FINDS}/me", headers=headers).json()["items"][0]
    assert (mine["status"], mine["verified_purchase_count"], mine["verification_reason"]) == ("pending", 2, "PROVIDER_TIMEOUT")
    assert "stays pending" in mine["verification_message"]


# If the original order is no longer in the history, the review stays pending with an explanation.
def test_original_no_longer_accessible(client, campus, world) -> None:
    headers, user, response = review_after(client, campus, world, 2)
    account = world.account(user)
    newest = account.history[0].order_id
    account.history = [s for s in account.history if s.order_id != newest]
    body = client.post(f"{FINDS}/{response.json()['id']}/verify", headers=headers).json()
    assert (body["status"], body["verified_purchase_count"]) == ("pending", 2)
    assert body["verification_reason"] == "ORIGINAL_PURCHASE_NOT_ACCESSIBLE"


# A different Swiggy account cannot complete someone's Repeat-3, and verification needs a connection.
def test_account_change_cannot_mix_evidence(client, campus, world) -> None:
    headers, user, response = review_after(client, campus, world, 1)
    find_id = response.json()["id"]
    world.accounts[user] = world.accounts[user].__class__()  # reconnected with ANOTHER Swiggy account...
    add_purchases(world.accounts[user], 5, prefix="7000")  # ...that has 5 such purchases of its own
    body = client.post(f"{FINDS}/{find_id}/verify", headers=headers).json()
    assert (body["status"], body["verified_purchase_count"]) == ("pending", 1)
    del world.connections[user]  # disconnected
    blocked = client.post(f"{FINDS}/{find_id}/verify", headers=headers)
    assert blocked.status_code == 403 and blocked.json()["detail"]["code"] == "SWIGGY_CONNECTION_REQUIRED"


# Creating a second review of the same dish from the same restaurant is refused.
def test_duplicate_review_rejected(client, campus, world) -> None:
    headers, user, first = review_after(client, campus, world, 2)
    assert first.status_code == 201
    older_order = world.account(user).history[1].order_id
    duplicate = create(client, headers, world.ref(user, older_order), dish_name="  paneer ROLL ")
    assert duplicate.status_code == 409 and duplicate.json()["detail"]["code"] == "DUPLICATE_CAMPUS_FIND"


# Two simultaneous submissions for the same dish: exactly one review is saved, the other gets "duplicate".
def test_concurrent_submissions(client, campus, db_session, monkeypatch) -> None:
    _, user = student(client, campus)
    fake = FakeSwiggyWorld()
    account = fake.account(user)
    account.delay = 0.01  # both requests wait for "Swiggy" at the same time
    (order_id,) = add_purchases(account, 1)
    ref = fake.ref(user, order_id)
    monkeypatch.setattr(CampusFindRepository, "has_duplicate", lambda *args: False)  # force the database guard
    request = CampusFindCreate(order_ref=ref, dish_name="Paneer Roll", rating=4, review="ok", share_confirmed=True)
    services = [
        CampusFindService(CampusFindRepository(db_session), fake.service(user), user, campus.id,
                          CampusFindVoteRepository(db_session))
        for _ in range(2)
    ]

    # Sends both creates at once.
    async def both():
        return await asyncio.gather(*(service.create(request) for service in services), return_exceptions=True)

    results = asyncio.run(both())
    assert sum(isinstance(result, DuplicateCampusFindError) for result in results) == 1
    assert db_session.scalar(select(func.count()).select_from(CampusFind).where(CampusFind.user_id == user)) == 1


# ---------- purchase checks at creation ----------


# Missing or wrong order identity, an undelivered order, and an unclear total are refused (422).
@pytest.mark.parametrize(
    "order_details, code",
    [
        (details("8000001", identity=None), "ORDER_IDENTITY_MISSING"),
        (details("8000001", identity="8000999"), "ORDER_IDENTITY_MISMATCH"),
        (details("8000001", status="Cancelled"), "ORDER_NOT_DELIVERED"),
        (details("8000001", order_total_paise=None), "ORDER_TOTAL_UNCONFIRMED"),
        (details("8000001", items=[item("Veg Roll")]), "DISH_NOT_IN_ORDER"),
    ],
)
def test_unverifiable_purchase_rejected(client, campus, world, order_details, code) -> None:
    headers, user = student(client, campus)
    world.account(user).add(summary("8000001"), order_details)
    response = create(client, headers, world.ref(user, "8000001"))
    assert response.status_code == 422 and response.json()["detail"]["code"] == code
    assert client.get(f"{FINDS}/me", headers=headers).json()["count"] == 0


# Another student's order_ref and an expired order_ref are refused.
def test_foreign_or_expired_reference_rejected(client, campus, world) -> None:
    headers, user = student(client, campus)
    (order_id,) = add_purchases(world.account(user), 1)
    ref = world.ref(user, order_id)
    other_headers, other = student(client, campus)
    world.account(other)
    assert create(client, other_headers, ref).status_code == 404
    world.store._refs[ref].expires_at = 0
    assert create(client, headers, ref).status_code == 404


# Money: the order total in exact paise; a per-unit price only for quantity 1; no discount -> null.
def test_money_fields(client, campus, world) -> None:
    headers, user = student(client, campus)
    account = world.account(user)
    account.add(summary("8000101"), details("8000101", [item(line_price_paise=11200)], order_total_paise=15000))
    account.add(summary("8000102"), details("8000102", [item("Veg Roll", quantity=2, line_price_paise=22400)]))
    single = create(client, headers, world.ref(user, "8000101")).json()
    assert (single["order_total_paise"], single["item_price_paise"], single["discount_paise"]) == (15000, 11200, None)
    double = create(client, headers, world.ref(user, "8000102"), dish_name="Veg Roll").json()
    assert double["quantity"] == 2 and double["item_price_paise"] is None  # line price may cover both units


# ---------- visibility, campus isolation ----------


# Pending reviews: visible to the author (list and by id), hidden from the feed and from everyone else.
def test_pending_visibility(client, campus, world) -> None:
    headers, _, response = review_after(client, campus, world, 1)
    find_id = response.json()["id"]
    mine = client.get(f"{FINDS}/me", headers=headers).json()
    assert mine["count"] == 1 and mine["items"][0]["status"] == "pending"
    assert client.get(f"{FINDS}/me", params={"status": "published"}, headers=headers).json()["count"] == 0
    assert client.get(f"{FINDS}/{find_id}", headers=headers).json()["verification_reason"] == "NEEDS_MORE_PURCHASES"
    other_headers, _ = student(client, campus)
    assert client.get(FINDS, headers=other_headers).json()["total"] == 0
    assert client.get(FINDS, headers=headers).json()["total"] == 0  # not even in the author's own feed
    assert client.get(f"{FINDS}/{find_id}", headers=other_headers).status_code == 404


# Published posts are visible inside the same campus only.
def test_campus_isolation(client, campus, world, db_session) -> None:
    headers, _, response = review_after(client, campus, world, 3)
    find_id = response.json()["id"]
    other_campus = Campus(name="Other Campus", slug=f"other-{uuid.uuid4().hex[:8]}", city="Delhi")
    db_session.add(other_campus)
    db_session.flush()
    outsider_headers, _ = student(client, other_campus)
    assert client.get(FINDS, headers=outsider_headers).json()["total"] == 0
    assert client.get(f"{FINDS}/{find_id}", headers=outsider_headers).status_code == 404
    classmate_headers, _ = student(client, campus)
    assert client.get(f"{FINDS}/{find_id}", headers=classmate_headers).json()["is_mine"] is False


# ---------- feed filters, sorting, paging ----------


# Budget filter uses the per-unit dish price; posts with an unknown price are left out of it.
def test_feed_budget_filter(client, campus, world, db_session) -> None:
    headers, user = student(client, campus)
    published_post(db_session, user, campus.id, "Cheap Roll", 9000, total=12000)
    published_post(db_session, user, campus.id, "Pricey Roll", 25000, total=40000)
    published_post(db_session, user, campus.id, "Unknown Price Roll", None, total=10000)
    names = lambda params: [p["dish_name"] for p in client.get(FINDS, params=params, headers=headers).json()["items"]]
    assert names({"max_price_paise": 15000}) == ["Cheap Roll"]
    assert sorted(names({"max_order_total_paise": 15000})) == ["Cheap Roll", "Unknown Price Roll"]
    assert len(names({})) == 3
    assert names({"query": "pricey"}) == ["Pricey Roll"]
    assert names({"query": "%"}) == []  # search text is matched literally


# Sorting (latest, price, rating), min_rating, and stable paging with limit/offset.
def test_feed_sorting_and_paging(client, campus, world, db_session) -> None:
    headers, user = student(client, campus)
    published_post(db_session, user, campus.id, "A", 15000, rating=3, minutes_ago=30)
    published_post(db_session, user, campus.id, "B", None, rating=5, minutes_ago=20)
    published_post(db_session, user, campus.id, "C", 9000, rating=4, minutes_ago=10)
    names = lambda params: [p["dish_name"] for p in client.get(FINDS, params=params, headers=headers).json()["items"]]
    assert names({}) == ["C", "B", "A"]
    assert names({"sort": "price_low_to_high"}) == ["C", "A", "B"]  # unknown price last
    assert names({"sort": "rating_high_to_low"}) == ["B", "C", "A"]
    assert names({"min_rating": 4}) == ["C", "B"]
    page = client.get(FINDS, params={"limit": 2, "offset": 2}, headers=headers).json()
    assert [p["dish_name"] for p in page["items"]] == ["A"] and page["total"] == 3
    assert client.get(FINDS, params={"sort": "random"}, headers=headers).status_code == 422
    assert client.get(FINDS, params={"limit": 51}, headers=headers).status_code == 422


# ---------- validation ----------


# Rating 1-5 (whole numbers only), review 1-500 characters, consent required, a dish required.
@pytest.mark.parametrize(
    "fields",
    [{"rating": 0}, {"rating": 6}, {"rating": "5"}, {"rating": 4.5}, {"rating": True},
     {"review": ""}, {"review": "   "}, {"review": "x" * 501},
     {"share_confirmed": False}, {"share_confirmed": "true"}, {"share_confirmed": None},
     {"dish_name": None}, {"order_ref": ""}],
)
def test_invalid_input_rejected(client, campus, world, fields) -> None:
    headers, user = student(client, campus)
    (order_id,) = add_purchases(world.account(user), 1)
    assert create(client, headers, world.ref(user, order_id), **fields).status_code == 422
    assert world.account(user).detail_calls == []  # rejected before any Swiggy call


# Forged prices, counts, status, campus or user from the client are rejected.
@pytest.mark.parametrize(
    "forged",
    [{"order_total_paise": 1}, {"item_price_paise": 1}, {"discount_paise": 99999}, {"verified_purchase_count": 3},
     {"verified_purchase": True}, {"repeat_purchase_verified": True}, {"status": "published"},
     {"required_purchase_count": 1}, {"campus_id": str(uuid.uuid4())}, {"user_id": str(uuid.uuid4())}],
)
def test_forged_fields_rejected(client, campus, world, forged) -> None:
    headers, user = student(client, campus)
    (order_id,) = add_purchases(world.account(user), 1)
    assert create(client, headers, world.ref(user, order_id), **forged).status_code == 422


# ---------- edit and delete ----------


# Only the author can edit (rating and review only) or delete; purchase details never change.
def test_edit_and_delete_rules(client, campus, world) -> None:
    headers, _, response = review_after(client, campus, world, 1)
    before = response.json()
    find_id = before["id"]
    other_headers, _ = student(client, campus)
    assert client.patch(f"{FINDS}/{find_id}", json={"rating": 1}, headers=other_headers).status_code == 404
    assert client.delete(f"{FINDS}/{find_id}", headers=other_headers).status_code == 404
    for forged in ({"dish_name": "X"}, {"status": "published"}, {"verified_purchase_count": 3},
                   {"item_price_paise": 1}, {"restaurant_id": "r9"}, {}):
        assert client.patch(f"{FINDS}/{find_id}", json=forged, headers=headers).status_code == 422
    edited = client.patch(f"{FINDS}/{find_id}", json={"rating": 2, "review": "  Smaller than before.  "}, headers=headers)
    assert edited.status_code == 200
    after = edited.json()
    assert (after["rating"], after["review"]) == (2, "Smaller than before.")
    for field in ("dish_name", "restaurant_id", "order_total_paise", "item_price_paise", "status",
                  "verified_purchase_count", "verified_purchase", "quantity"):
        assert after[field] == before[field]
    assert client.delete(f"{FINDS}/{find_id}", headers=headers).status_code == 204
    assert client.get(f"{FINDS}/{find_id}", headers=headers).status_code == 404
    assert client.get(f"{FINDS}/me", headers=headers).json()["count"] == 0


# ---------- privacy and safety ----------


# Responses never contain raw order ids, fingerprints, emails or private provider data.
def test_responses_contain_no_private_data(client, campus, world, db_session) -> None:
    headers, user, response = review_after(client, campus, world, 3)
    order_ids = [s.order_id for s in world.account(user).history]
    fingerprint = db_session.scalar(select(CampusFind.purchase_fingerprint).where(CampusFind.user_id == user))
    email = db_session.scalar(select(User.email).where(User.id == user))
    other_headers, _ = student(client, campus)
    texts = [response.text, client.get(FINDS, headers=other_headers).text,
             client.get(f"{FINDS}/me", headers=headers).text,
             client.get(f"{FINDS}/{response.json()['id']}", headers=other_headers).text]
    for text in texts:
        for secret_value in [*order_ids, fingerprint, email, "purchase_fingerprint", "normalized_dish_name"]:
            assert secret_value not in text


# The database refuses to publish anything that has not passed Repeat-3 (including mock data).
@pytest.mark.parametrize(
    "broken",
    [{"verified_purchase_count": 2}, {"repeat_purchase_verified": False}, {"data_source": "mock"},
     {"order_total_paise": None}, {"published_at": None}, {"verified_purchase": False}],
)
def test_database_blocks_unverified_publication(client, campus, db_session, broken) -> None:
    _, user = student(client, campus)
    post = published_post(db_session, user, campus.id, "Guarded Roll", 1000)
    db_session.commit()
    for field, value in broken.items():
        setattr(post, field, value)
    with pytest.raises(IntegrityError):
        db_session.flush()
    db_session.rollback()


# Mock purchases can be saved for a demo but are never verified, counted or published.
def test_mock_review_never_published(client, campus, monkeypatch) -> None:
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "mock")
    monkeypatch.setattr(settings, "CAMPUS_FIND_VERIFY_COOLDOWN_SECONDS", 0)
    headers, _ = student(client, campus)
    orders = client.get("/api/v1/swiggy/orders", params={"limit": 15}, headers=headers).json()["orders"]
    ref = next(o["order_ref"] for o in orders if o["ordered_items_text"] == "2 x Mock Chicken Biryani")
    response = create(client, headers, ref, dish_name="Mock Chicken Biryani")
    assert response.status_code == 201
    body = response.json()
    assert (body["status"], body["data_source"], body["verified_purchase"], body["verified_purchase_count"]) == (
        "pending", "mock", False, 0)
    assert body["verification_reason"] == "MOCK_DATA_NOT_VERIFIABLE"
    blocked = client.post(f"{FINDS}/{body['id']}/verify", headers=headers)
    assert blocked.status_code == 409 and blocked.json()["detail"]["code"] == "MOCK_DATA_NOT_VERIFIABLE"


# No reward, wallet, coupon or order is created: no such tables exist and no ordering tool is allowed.
def test_no_rewards_or_orders(client, campus, world) -> None:
    review_after(client, campus, world, 3)
    assert set(Base.metadata.tables) == {"campuses", "users", "campus_finds", "campus_find_votes",
                                     "campus_pickup_points", "campus_drops", "campus_drop_participants",
                                         "campus_drop_menu_items", "campus_drop_baskets", "campus_drop_basket_items",
                                         # Task 09B email sign-up tables (auth only: no reward, wallet or order data)
                                         "pending_registrations", "auth_rate_events"}
    assert ALLOWED_TOOLS == {"search_restaurants", "get_restaurant_menu", "search_menu",
                             "get_addresses", "get_food_orders", "get_food_order_details"}


# Every Campus Finds endpoint requires the NSUT Bites login.
def test_authentication_required(client) -> None:
    some_id = uuid.uuid4()
    for method, path in [("get", FINDS), ("post", FINDS), ("get", f"{FINDS}/me"), ("get", f"{FINDS}/{some_id}"),
                         ("patch", f"{FINDS}/{some_id}"), ("delete", f"{FINDS}/{some_id}"),
                         ("post", f"{FINDS}/{some_id}/verify")]:
        assert getattr(client, method)(path).status_code == 401
