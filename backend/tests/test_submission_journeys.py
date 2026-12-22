"""Task 09B phase 5: the eight submission user journeys, end to end through the real API, in MOCK mode.

No server is started and Swiggy is never contacted: requests go through FastAPI's in-process TestClient,
SWIGGY_MCP_MODE is forced to "mock" for this test, emails go to the fake sender, and every record is
rolled back afterwards. Mock data is checked to be labelled as mock, and mock purchases are never verified.
"""

from sqlalchemy import func, select

from app.core.config import settings
from app.models import User
from tests.test_campus_drop_baskets import basket_url, confirm, finalize, put_basket, world  # noqa: F401 (fixture)
from tests.test_campus_drops import DROPS, clock  # noqa: F401 (fixture)

LOCATION = {"latitude": 28.6, "longitude": 77.0}  # test values only


# Walks journeys 1-8 as one new student (plus the fixture operator who finalizes the drop).
def test_eight_submission_journeys_in_mock_mode(client, campus, fake_email, db_session, monkeypatch, world, clock) -> None:  # noqa: F811
    monkeypatch.setattr(settings, "SWIGGY_MCP_MODE", "mock")
    op_headers, _, drop_id, dishes = world
    email = "journey.student@example.com"
    password = "a sentence long enough to pass"

    # 1. Register with email verification: no account until the emailed code is verified.
    started = client.post("/api/v1/auth/register/start", json={
        "full_name": "Journey Student", "email": email, "password": password, "campus_slug": campus.slug})
    assert started.status_code == 202
    assert db_session.scalar(select(func.count()).select_from(User).where(User.email == email)) == 0
    verified = client.post("/api/v1/auth/register/verify", json={
        "challenge_id": started.json()["challenge_id"], "otp": fake_email.last_code(email)})
    assert verified.status_code == 201

    # 2. Log in and view the profile: email verified, campus NOT verified.
    login = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert login.status_code == 200
    headers = {"Authorization": f"Bearer {login.json()['access_token']}"}
    me = client.get("/api/v1/users/me", headers=headers).json()
    assert (me["is_email_verified"], me["is_campus_verified"], me["role"]) == (True, False, "student")

    # 3. Browse restaurant discovery (mock mode is labelled as mock, never as live).
    search = client.get("/api/v1/restaurants/search", params={"query": "biryani", **LOCATION}, headers=headers)
    assert search.status_code == 200 and search.json()["data_source"] == "mock"
    restaurant_id = search.json()["restaurants"][0]["restaurant_id"]
    menu = client.get(f"/api/v1/restaurants/{restaurant_id}/menu", params=LOCATION, headers=headers)
    assert menu.status_code == 200 and menu.json()["data_source"] == "mock"

    # 4. View previous Swiggy orders (mock orders, labelled as mock).
    orders = client.get("/api/v1/swiggy/orders", params={"limit": 15}, headers=headers)
    assert orders.status_code == 200 and orders.json()["data_source"] == "mock"
    order_ref = next(o["order_ref"] for o in orders.json()["orders"] if o["ordered_items_text"] == "2 x Mock Chicken Biryani")

    # 5. Submit and inspect a Campus Find: a mock purchase is saved but NEVER verified or published.
    created = client.post("/api/v1/campus-finds", headers=headers, json={
        "order_ref": order_ref, "dish_name": "Mock Chicken Biryani", "rating": 4, "review": "Demo review.", "share_confirmed": True})
    assert created.status_code == 201
    find = client.get(f"/api/v1/campus-finds/{created.json()['id']}", headers=headers).json()
    assert (find["status"], find["data_source"], find["verified_purchase"], find["verified_purchase_count"]) == ("pending", "mock", False, 0)
    assert find["verification_reason"] == "MOCK_DATA_NOT_VERIFIABLE"

    # 6. Join a Campus Drop.
    assert client.post(f"{DROPS}/{drop_id}/join", headers=headers).status_code == 200

    # 7. Build and confirm the simulated basket.
    assert put_basket(client, headers, drop_id, [(dishes["roll"], 2)]).status_code == 200
    confirmed = confirm(client, headers, drop_id)
    assert confirmed.status_code == 200 and confirmed.json()["is_simulated"] is True

    # 8. Finalize the simulated delivery split (operator, after the cutoff): the only confirmed basket
    #    carries the whole simulated fee, and the estimate is labelled as a simulation.
    finalize(client, clock, op_headers, drop_id)
    basket = client.get(basket_url(drop_id), headers=headers).json()
    assert basket["estimated_delivery_share_paise"] == basket["group_delivery_fee_paise"]
    assert basket["estimated_total_paise"] == basket["food_subtotal_paise"] + basket["estimated_delivery_share_paise"]
    assert basket["is_simulated"] is True and basket["simulation_notice"]
