"""Pickup points and Campus Drops. All data is fictional and rolled back after each test.

The service's clock is replaced by a test clock, so tests can "move time" past the booking cutoff
or the pickup window without waiting.
"""

import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import func, select

from app.core.database import Base
from app.integrations.swiggy.client import ALLOWED_TOOLS, SwiggyMcpClient
from app.models import (
    Campus,
    CampusDrop,
    CampusDropBasket,
    CampusDropMenuItem,
    CampusDropParticipant,
    CampusPickupPoint,
    User,
)
from app.services import campus_drop_service
from tests.test_swiggy_connection import make_user

POINTS = "/api/v1/campus/pickup-points"
DROPS = "/api/v1/campus-drops"
START = datetime(2030, 1, 10, 6, 0, tzinfo=timezone.utc)  # 11:30 in Asia/Kolkata


# A clock the tests can move forward.
class TestClock:
    __test__ = False  # not a test class

    # Starts at a fixed moment.
    def __init__(self) -> None:
        self.now = START

    # Moves the clock forward.
    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


# Replaces the Campus Drop service clock with the test clock.
@pytest.fixture()
def clock(monkeypatch) -> TestClock:
    test_clock = TestClock()
    monkeypatch.setattr(campus_drop_service, "_utc_now", lambda: test_clock.now)
    return test_clock


# Registers a student; returns (headers, user id).
def student(client, campus: Campus) -> tuple[dict[str, str], uuid.UUID]:
    headers, user_id = make_user(client, campus)
    return headers, uuid.UUID(user_id)


# Registers a user and makes them a campus operator (test data only; rolled back after the test).
# It commits (in tests that only ends a savepoint), so a later service rollback cannot undo the role.
def operator(client, campus: Campus, db_session, role: str = "operator") -> dict[str, str]:
    headers, user_id = student(client, campus)
    db_session.get(User, user_id).role = role
    db_session.commit()
    return headers


# Creates a pickup point through the API and returns its id.
def create_point(client, headers, name: str = "Main Gate Pickup") -> str:
    body = {"name": name, "description": "Collect food near the gate", "latitude": 28.0, "longitude": 77.0}
    response = client.post(POINTS, json=body, headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


# A valid drop request: cutoff 1 hour after START, pickup 30-60 minutes after the cutoff.
def drop_body(point_id: str, **overrides) -> dict:
    body = {
        "title": "Lunch Campus Drop", "pickup_point_id": point_id, "restaurant_id": "demo-rest-1",
        "restaurant_name": "Demo Kitchen (fictional)",
        "booking_cutoff": (START + timedelta(hours=1)).isoformat(),
        "pickup_start": (START + timedelta(hours=1, minutes=30)).isoformat(),
        "pickup_end": (START + timedelta(hours=2)).isoformat(),
        "target_participants": 5, "capacity": 10,
    }
    body.update(overrides)
    return body


# Creates a drop through the API and returns its id.
def create_drop(client, headers, point_id: str, **overrides) -> str:
    response = client.post(DROPS, json=drop_body(point_id, **overrides), headers=headers)
    assert response.status_code == 201, response.text
    return response.json()["id"]


# An operator, their pickup point and one open drop (target 5, capacity 10) on the test campus.
@pytest.fixture()
def setup(client, campus, db_session, clock):
    op_headers = operator(client, campus, db_session)
    point_id = create_point(client, op_headers)
    drop_id = create_drop(client, op_headers, point_id)
    return op_headers, point_id, drop_id


# Joins a drop as `count` new students; returns their headers.
def join_as_new_students(client, campus, drop_id: str, count: int) -> list[dict[str, str]]:
    all_headers = []
    for _ in range(count):
        headers, _ = student(client, campus)
        assert client.post(f"{DROPS}/{drop_id}/join", headers=headers).status_code == 200
        all_headers.append(headers)
    return all_headers


# Creates another campus (test data only; committed like operator() so a service rollback keeps it).
def other_campus(db_session) -> Campus:
    campus = Campus(name="Other Campus", slug=f"other-{uuid.uuid4().hex[:8]}", city="Delhi")
    db_session.add(campus)
    db_session.commit()
    return campus


# ---------- pickup points (1-5) ----------


# 1: an operator creates a pickup point on their campus; students of that campus can list it.
def test_create_pickup_point(client, campus, db_session) -> None:
    op_headers = operator(client, campus, db_session)
    body = {"name": "  Main   Gate Pickup ", "description": " Near the gate ", "latitude": 28.61, "longitude": 77.04}
    response = client.post(POINTS, json=body, headers=op_headers)
    assert response.status_code == 201
    point = response.json()
    assert (point["name"], point["description"], point["latitude"], point["is_active"]) == (
        "Main Gate Pickup", "Near the gate", 28.61, True)
    assert "not a university-approved or Swiggy-approved" in point["location_note"]
    student_headers, _ = student(client, campus)
    listed = client.get(POINTS, headers=student_headers).json()
    assert listed["count"] == 1 and listed["items"][0]["id"] == point["id"]


# 2: the same name (ignoring case and spaces) cannot be added twice on one campus; another campus may use it.
def test_duplicate_pickup_point(client, campus, db_session) -> None:
    op_headers = operator(client, campus, db_session)
    create_point(client, op_headers, "Main Gate Pickup")
    again = client.post(POINTS, json={"name": "main  GATE pickup", "latitude": 1, "longitude": 2}, headers=op_headers)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "DUPLICATE_PICKUP_POINT"
    other_op = operator(client, other_campus(db_session), db_session)
    assert client.post(POINTS, json={"name": "Main Gate Pickup", "latitude": 1, "longitude": 2},
                       headers=other_op).status_code == 201


# 3: impossible coordinates (and non-numbers) are refused; unknown fields such as campus_id too.
@pytest.mark.parametrize("fields", [
    {"latitude": 90.1}, {"latitude": -91}, {"longitude": 180.5}, {"longitude": -181},
    {"latitude": "28.0"}, {"latitude": True}, {"name": "   "}, {"campus_id": str(uuid.uuid4())},
])
def test_invalid_pickup_point(client, campus, db_session, fields) -> None:
    op_headers = operator(client, campus, db_session)
    body = {"name": "Gate", "latitude": 28.0, "longitude": 77.0, **fields}
    assert client.post(POINTS, json=body, headers=op_headers).status_code == 422


# 4: students cannot create pickup points; the login is required for both endpoints.
def test_unauthorized_pickup_point_creation(client, campus) -> None:
    student_headers, _ = student(client, campus)
    response = client.post(POINTS, json={"name": "Gate", "latitude": 1, "longitude": 2}, headers=student_headers)
    assert response.status_code == 403 and response.json()["detail"]["code"] == "OPERATOR_REQUIRED"
    assert client.get(POINTS).status_code == 401
    assert client.post(POINTS, json={"name": "Gate", "latitude": 1, "longitude": 2}).status_code == 401


# 5: students only see their own campus's active pickup points.
def test_cross_campus_pickup_points(client, campus, db_session) -> None:
    create_point(client, operator(client, campus, db_session), "Our Gate")
    outsider_campus = other_campus(db_session)
    create_point(client, operator(client, outsider_campus, db_session), "Their Gate")
    outsider_headers, _ = student(client, outsider_campus)
    assert [p["name"] for p in client.get(POINTS, headers=outsider_headers).json()["items"]] == ["Their Gate"]


# ---------- creating drops (6-10, 39, 40) ----------


# 6: an operator creates a drop; the backend sets status, restaurant source and counts.
def test_create_drop(client, campus, db_session, clock) -> None:
    op_headers = operator(client, campus, db_session)
    point_id = create_point(client, op_headers)
    response = client.post(DROPS, json=drop_body(point_id), headers=op_headers)
    assert response.status_code == 201
    drop = response.json()
    assert (drop["status"], drop["restaurant_source"], drop["participant_count"], drop["remaining_capacity"]) == (
        "open", "operator_configured", 0, 10)
    assert drop["booking_open"] is True and drop["can_join"] is True and drop["is_simulated"] is True
    assert "not a minimum" in drop["target_note"] and "No Swiggy order" in drop["simulation_notice"]
    assert drop["pickup_point"]["name"] == "Main Gate Pickup"


# 7, 39: times out of order, a cutoff in the past, or times without a time zone are refused.
@pytest.mark.parametrize("overrides, status", [
    ({"booking_cutoff": (START + timedelta(hours=2)).isoformat()}, 422),  # cutoff after pickup start
    ({"pickup_end": (START + timedelta(hours=1, minutes=30)).isoformat()}, 422),  # end equals start
    ({"booking_cutoff": (START - timedelta(minutes=1)).isoformat()}, 422),  # cutoff already passed
    ({"booking_cutoff": "2030-01-10T07:00:00"}, 422),  # no time zone
])
def test_invalid_timestamps(client, setup, overrides, status) -> None:
    op_headers, point_id, _ = setup
    response = client.post(DROPS, json=drop_body(point_id, restaurant_id="other", **overrides), headers=op_headers)
    assert response.status_code == status


# 8: target must be positive, capacity at least the target and within the prototype limit; forged fields refused.
@pytest.mark.parametrize("overrides", [
    {"target_participants": 0}, {"target_participants": -1}, {"capacity": 4}, {"capacity": 51},
    {"capacity": "10"}, {"status": "locked"}, {"restaurant_source": "swiggy_live"},
    {"participant_count": 3}, {"remaining_capacity": 99}, {"campus_id": str(uuid.uuid4())},
])
def test_invalid_target_and_capacity(client, setup, overrides) -> None:
    op_headers, point_id, _ = setup
    response = client.post(DROPS, json=drop_body(point_id, restaurant_id="other", **overrides), headers=op_headers)
    assert response.status_code == 422


# 9: an inactive pickup point cannot be used for a new drop.
def test_inactive_pickup_point_rejected(client, campus, db_session, setup) -> None:
    op_headers, point_id, _ = setup
    db_session.get(CampusPickupPoint, uuid.UUID(point_id)).is_active = False
    db_session.commit()
    response = client.post(DROPS, json=drop_body(point_id, restaurant_id="other"), headers=op_headers)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "PICKUP_POINT_INACTIVE"
    student_headers, _ = student(client, campus)
    assert client.get(POINTS, headers=student_headers).json()["count"] == 0


# 10: an operator cannot create a drop at another campus's pickup point (also blocked by the database).
def test_cross_campus_drop_creation(client, db_session, setup) -> None:
    _, point_id, _ = setup
    outsider_op = operator(client, other_campus(db_session), db_session)
    response = client.post(DROPS, json=drop_body(point_id), headers=outsider_op)
    assert response.status_code == 404 and response.json()["detail"]["code"] == "PICKUP_POINT_NOT_FOUND"


# 39: times sent in Indian time are stored in UTC and shown back in both UTC and Asia/Kolkata.
def test_timezone_handling(client, setup, db_session) -> None:
    op_headers, point_id, _ = setup
    body = drop_body(point_id, restaurant_id="tz", booking_cutoff="2030-01-10T12:30:00+05:30",
                     pickup_start="2030-01-10T13:00:00+05:30", pickup_end="2030-01-10T13:30:00+05:30")
    drop = client.post(DROPS, json=body, headers=op_headers).json()
    assert drop["booking_cutoff"] == "2030-01-10T07:00:00Z"
    assert drop["booking_cutoff_local"] == "2030-01-10T12:30:00+05:30"
    assert (drop["pickup_start_local"], drop["pickup_end_local"]) == ("2030-01-10T13:00:00+05:30", "2030-01-10T13:30:00+05:30")
    assert drop["timezone"] == "Asia/Kolkata"
    stored = db_session.get(CampusDrop, uuid.UUID(drop["id"])).booking_cutoff
    assert stored == datetime(2030, 1, 10, 7, 0, tzinfo=timezone.utc)


# 40: a second ACTIVE drop for the same restaurant, pickup point and window is refused;
# after the first one is cancelled, the slot can be used again.
def test_duplicate_active_drop(client, setup) -> None:
    op_headers, point_id, drop_id = setup
    duplicate = client.post(DROPS, json=drop_body(point_id), headers=op_headers)
    assert duplicate.status_code == 409 and duplicate.json()["detail"]["code"] == "DUPLICATE_CAMPUS_DROP"
    cancel = client.post(f"{DROPS}/{drop_id}/cancel", json={"reason": "Restaurant closed for repairs"}, headers=op_headers)
    assert cancel.status_code == 200
    assert client.post(DROPS, json=drop_body(point_id), headers=op_headers).status_code == 201


# ---------- joining and leaving (11-24) ----------


# 11, 23, 24: a student joins; counts and remaining places are correct.
def test_join(client, campus, setup) -> None:
    _, _, drop_id = setup
    headers, _ = student(client, campus)
    response = client.post(f"{DROPS}/{drop_id}/join", headers=headers)
    assert response.status_code == 200
    body = response.json()
    assert (body["participant_count"], body["remaining_capacity"], body["is_joined_by_me"], body["can_join"]) == (1, 9, True, False)
    assert body["target_reached"] is False and "not an order" in body["message"]
    join_as_new_students(client, campus, drop_id, 2)
    seen = client.get(f"{DROPS}/{drop_id}", headers=headers).json()
    assert (seen["participant_count"], seen["remaining_capacity"]) == (3, 7)


# 12: joining again does not take another place or create another row.
def test_duplicate_join(client, campus, db_session, setup) -> None:
    _, _, drop_id = setup
    headers, user_id = student(client, campus)
    for _ in range(3):
        body = client.post(f"{DROPS}/{drop_id}/join", headers=headers).json()
        assert (body["participant_count"], body["remaining_capacity"]) == (1, 9)
    rows = select(func.count()).select_from(CampusDropParticipant).where(CampusDropParticipant.user_id == user_id)
    assert db_session.scalar(rows) == 1


# 13: a full drop refuses new students (but someone already in it can "join" again harmlessly).
def test_full_drop(client, campus, setup) -> None:
    op_headers, point_id, _ = setup
    small = create_drop(client, op_headers, point_id, restaurant_id="small", target_participants=1, capacity=2)
    first, _ = join_as_new_students(client, campus, small, 2)
    late, _ = student(client, campus)
    response = client.post(f"{DROPS}/{small}/join", headers=late)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "CAMPUS_DROP_FULL"
    assert client.get(f"{DROPS}/{small}", headers=late).json()["can_join"] is False
    assert client.post(f"{DROPS}/{small}/join", headers=first).status_code == 200


# 14, 22: after the cutoff, joining and leaving are refused even though the stored status is still "open".
def test_join_and_leave_after_cutoff(client, campus, clock, setup) -> None:
    _, _, drop_id = setup
    (member,) = join_as_new_students(client, campus, drop_id, 1)
    newcomer, _ = student(client, campus)
    clock.advance(hours=1)  # exactly at the cutoff
    for headers, action in [(newcomer, "join"), (member, "leave")]:
        response = client.post(f"{DROPS}/{drop_id}/{action}", headers=headers)
        assert response.status_code == 409 and response.json()["detail"]["code"] == "BOOKING_CUTOFF_PASSED"
    view = client.get(f"{DROPS}/{drop_id}", headers=newcomer).json()
    assert (view["status"], view["booking_open"], view["can_join"]) == ("open", False, False)
    assert client.get(f"{DROPS}/{drop_id}", headers=member).json()["participant_count"] == 1


# 15, 16: locked and cancelled drops refuse joining.
def test_join_locked_or_cancelled(client, campus, clock, setup) -> None:
    op_headers, point_id, drop_id = setup
    join_as_new_students(client, campus, drop_id, 1)
    later = create_drop(client, op_headers, point_id, restaurant_id="later",
                        booking_cutoff=(START + timedelta(hours=3)).isoformat(),
                        pickup_start=(START + timedelta(hours=4)).isoformat(),
                        pickup_end=(START + timedelta(hours=5)).isoformat())
    client.post(f"{DROPS}/{later}/cancel", json={"reason": "Pickup area closed by campus security"}, headers=op_headers)
    clock.advance(hours=1, minutes=5)
    assert client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers).json()["status"] == "locked"
    headers, _ = student(client, campus)
    locked = client.post(f"{DROPS}/{drop_id}/join", headers=headers)
    assert locked.status_code == 409 and locked.json()["detail"]["code"] == "DROP_LOCKED"
    cancelled = client.post(f"{DROPS}/{later}/join", headers=headers)
    assert cancelled.status_code == 409 and cancelled.json()["detail"]["code"] == "DROP_CANCELLED"


# 17: students of another campus cannot see or join the drop.
def test_cross_campus_join(client, db_session, setup) -> None:
    _, _, drop_id = setup
    outsider, _ = student(client, other_campus(db_session))
    assert client.post(f"{DROPS}/{drop_id}/join", headers=outsider).status_code == 404
    assert client.get(f"{DROPS}/{drop_id}", headers=outsider).status_code == 404
    assert client.get(DROPS, headers=outsider).json()["total"] == 0


# 18, 19, 20, 21: leaving frees a place, leaving again frees nothing more, and rejoining works before the cutoff.
def test_leave_release_repeat_and_rejoin(client, campus, db_session, setup) -> None:
    op_headers, point_id, _ = setup
    small = create_drop(client, op_headers, point_id, restaurant_id="small", target_participants=1, capacity=2)
    first, second = join_as_new_students(client, campus, small, 2)
    left = client.post(f"{DROPS}/{small}/leave", headers=first).json()
    assert (left["participant_count"], left["remaining_capacity"], left["is_joined_by_me"]) == (1, 1, False)
    for _ in range(2):  # leaving again frees no extra place
        again = client.post(f"{DROPS}/{small}/leave", headers=first)
        assert again.status_code == 200 and again.json()["remaining_capacity"] == 1
    newcomer, _ = student(client, campus)
    assert client.post(f"{DROPS}/{small}/join", headers=newcomer).status_code == 200  # the freed place is used
    assert client.post(f"{DROPS}/{small}/join", headers=first).json()["detail"]["code"] == "CAMPUS_DROP_FULL"
    client.post(f"{DROPS}/{small}/leave", headers=second)
    rejoined = client.post(f"{DROPS}/{small}/join", headers=first).json()
    assert (rejoined["is_joined_by_me"], rejoined["participant_count"]) == (True, 2)
    statuses = db_session.scalars(select(CampusDropParticipant.status).where(
        CampusDropParticipant.campus_drop_id == uuid.UUID(small))).all()
    assert sorted(statuses) == ["joined", "joined", "left"]  # one row per student, reused on rejoin


# ---------- finalization (25-33) ----------


# 25-29: finalization never cancels for low demand. 0 -> closed_empty; 1 or more -> locked, target or not.
@pytest.mark.parametrize("joined, target, capacity, status, target_reached", [
    (0, 5, 10, "closed_empty", False),
    (1, 5, 10, "locked", False),
    (2, 5, 10, "locked", False),
    (5, 5, 10, "locked", True),
    (7, 5, 10, "locked", True),
    (3, 10, 15, "locked", False),  # the business example: target 10, capacity 15, three students
])
def test_finalize_outcomes(client, campus, clock, setup, joined, target, capacity, status, target_reached) -> None:
    op_headers, point_id, _ = setup
    drop_id = create_drop(client, op_headers, point_id, restaurant_id="final",
                          target_participants=target, capacity=capacity)
    join_as_new_students(client, campus, drop_id, joined)
    clock.advance(hours=1, minutes=1)
    response = client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers)
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["participant_count"], body["target_reached"]) == (status, joined, target_reached)
    assert body["cancellation_reason"] is None
    assert (body["locked_at"] is not None) is (status == "locked")
    if status == "locked":
        assert "goes ahead" in body["status_message"] and "no Swiggy order" in body["status_message"]


# 30: finalizing before the cutoff is refused and changes nothing.
def test_finalize_before_cutoff(client, campus, setup) -> None:
    op_headers, _, drop_id = setup
    join_as_new_students(client, campus, drop_id, 1)
    response = client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers)
    assert response.status_code == 409 and response.json()["detail"]["code"] == "BOOKING_CUTOFF_NOT_REACHED"
    assert client.get(f"{DROPS}/{drop_id}", headers=op_headers).json()["status"] == "open"


# 31: after the pickup window has ended, a drop with students is NOT locked as a delivery (clear error);
# an empty one can still be closed; the operator can then cancel the expired one for an operational reason.
def test_expired_pickup_window(client, campus, clock, setup) -> None:
    op_headers, point_id, drop_id = setup
    empty = create_drop(client, op_headers, point_id, restaurant_id="empty")
    join_as_new_students(client, campus, drop_id, 2)
    clock.advance(hours=2)  # exactly at pickup_end
    expired = client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers)
    assert expired.status_code == 409 and expired.json()["detail"]["code"] == "PICKUP_WINDOW_EXPIRED"
    assert "pickup window has already ended" in expired.json()["detail"]["message"]
    assert client.get(f"{DROPS}/{drop_id}", headers=op_headers).json()["status"] == "open"
    assert client.post(f"{DROPS}/{empty}/finalize", headers=op_headers).json()["status"] == "closed_empty"
    cancelled = client.post(f"{DROPS}/{drop_id}/cancel", json={"reason": "Pickup window missed by operations"},
                            headers=op_headers).json()
    assert cancelled["status"] == "cancelled"


# 32: finalizing again changes nothing (same status, same locked_at, same count).
def test_repeated_finalization(client, campus, clock, setup) -> None:
    op_headers, _, drop_id = setup
    join_as_new_students(client, campus, drop_id, 2)
    clock.advance(hours=1, minutes=1)
    first = client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers).json()
    clock.advance(minutes=10)
    second = client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers).json()
    assert (second["status"], second["locked_at"], second["participant_count"]) == ("locked", first["locked_at"], 2)
    assert "already finalized" in second["message"]


# 33, 34: students cannot finalize or cancel; operators of another campus cannot either.
def test_unauthorized_finalize_and_cancel(client, campus, db_session, clock, setup) -> None:
    _, _, drop_id = setup
    student_headers, _ = student(client, campus)
    outsider_op = operator(client, other_campus(db_session), db_session)
    clock.advance(hours=1, minutes=1)
    reason = {"reason": "Restaurant closed unexpectedly"}
    assert client.post(f"{DROPS}/{drop_id}/finalize", headers=student_headers).json()["detail"]["code"] == "OPERATOR_REQUIRED"
    assert client.post(f"{DROPS}/{drop_id}/cancel", json=reason, headers=student_headers).status_code == 403
    assert client.post(f"{DROPS}/{drop_id}/finalize", headers=outsider_op).status_code == 404
    assert client.post(f"{DROPS}/{drop_id}/cancel", json=reason, headers=outsider_op).status_code == 404
    assert client.post(f"{DROPS}/{drop_id}/finalize").status_code == 401


# 35: operators (and admins) can cancel with a clear reason; a reason is required; invalid transitions refused.
def test_operational_cancellation(client, campus, db_session, clock, setup) -> None:
    op_headers, point_id, drop_id = setup
    for bad in ({}, {"reason": "short"}, {"reason": "          "}, {"reason": "Rain storm on campus", "status": "x"}):
        assert client.post(f"{DROPS}/{drop_id}/cancel", json=bad, headers=op_headers).status_code == 422
    admin_headers = operator(client, campus, db_session, role="admin")
    response = client.post(f"{DROPS}/{drop_id}/cancel", json={"reason": "  Heavy rain: pickup area flooded  "},
                           headers=admin_headers)
    assert response.status_code == 200
    body = response.json()
    assert (body["status"], body["cancellation_reason"], body["booking_open"]) == (
        "cancelled", "Heavy rain: pickup area flooded", False)
    again = client.post(f"{DROPS}/{drop_id}/cancel", json={"reason": "Second cancellation"}, headers=op_headers)
    assert again.status_code == 409 and again.json()["detail"]["code"] == "DROP_ALREADY_CANCELLED"
    finalize = client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers)
    assert finalize.status_code == 409 and finalize.json()["detail"]["code"] == "DROP_CANCELLED"
    empty = create_drop(client, op_headers, point_id, restaurant_id="empty")
    clock.advance(hours=1, minutes=1)
    client.post(f"{DROPS}/{empty}/finalize", headers=op_headers)
    closed = client.post(f"{DROPS}/{empty}/cancel", json={"reason": "Nothing to deliver here"}, headers=op_headers)
    assert closed.status_code == 409 and closed.json()["detail"]["code"] == "DROP_CLOSED_EMPTY"


# ---------- listing, privacy, safety (37, 38, 41, 42) ----------


# 37: /me lists only the drops the student is currently in.
def test_my_drops(client, campus, setup) -> None:
    op_headers, point_id, drop_id = setup
    other_drop = create_drop(client, op_headers, point_id, restaurant_id="other")
    headers, _ = student(client, campus)
    assert client.get(f"{DROPS}/me", headers=headers).json()["count"] == 0
    client.post(f"{DROPS}/{drop_id}/join", headers=headers)
    client.post(f"{DROPS}/{other_drop}/join", headers=headers)
    client.post(f"{DROPS}/{other_drop}/leave", headers=headers)
    mine = client.get(f"{DROPS}/me", headers=headers).json()
    assert mine["count"] == 1 and mine["items"][0]["id"] == drop_id and mine["items"][0]["is_joined_by_me"] is True


# 38: filters by status, restaurant and pickup point, with stable paging (soonest pickup first).
def test_filters_and_paging(client, campus, clock, setup) -> None:
    op_headers, point_id, first = setup
    second_point = create_point(client, op_headers, "Hostel Pickup")
    drops = [first]
    for hours in (2, 3, 4):
        drops.append(create_drop(
            client, op_headers, second_point if hours == 4 else point_id, restaurant_id=f"rest-{hours}",
            booking_cutoff=(START + timedelta(hours=hours)).isoformat(),
            pickup_start=(START + timedelta(hours=hours, minutes=30)).isoformat(),
            pickup_end=(START + timedelta(hours=hours + 1)).isoformat()))
    client.post(f"{DROPS}/{drops[1]}/cancel", json={"reason": "Restaurant closed for the day"}, headers=op_headers)
    headers, _ = student(client, campus)
    ids = lambda **params: [d["id"] for d in client.get(DROPS, params=params, headers=headers).json()["items"]]
    assert ids() == drops
    assert ids(status="cancelled") == [drops[1]] and ids(status="open") == [drops[0], drops[2], drops[3]]
    assert ids(restaurant_id="rest-3") == [drops[2]] and ids(pickup_point_id=second_point) == [drops[3]]
    pages = [client.get(DROPS, params={"limit": 3, "offset": offset}, headers=headers).json() for offset in (0, 3)]
    assert [d["id"] for page in pages for d in page["items"]] == drops and pages[1]["total"] == 4
    assert client.get(DROPS, params={"status": "pending"}, headers=headers).status_code == 422
    assert client.get(DROPS, params={"limit": 51}, headers=headers).status_code == 422


# Reading a drop after its cutoff does not change its status (GET never writes).
def test_get_does_not_change_state(client, campus, clock, db_session, setup) -> None:
    _, _, drop_id = setup
    headers, _ = student(client, campus)
    clock.advance(hours=3)
    client.get(DROPS, headers=headers)
    client.get(f"{DROPS}/{drop_id}", headers=headers)
    assert db_session.get(CampusDrop, uuid.UUID(drop_id)).status == "open"


# 41: no participant names, emails or ids appear anywhere, only counts.
def test_no_private_participant_information(client, campus, db_session, setup) -> None:
    _, _, drop_id = setup
    headers, user_id = student(client, campus)
    client.post(f"{DROPS}/{drop_id}/join", headers=headers)
    email = db_session.scalar(select(User.email).where(User.id == user_id))
    viewer, _ = student(client, campus)
    texts = [client.get(DROPS, headers=viewer).text, client.get(f"{DROPS}/{drop_id}", headers=viewer).text,
             client.get(f"{DROPS}/me", headers=headers).text, client.post(f"{DROPS}/{drop_id}/join", headers=headers).text]
    for text in texts:
        for private_value in (str(user_id), email, '"participants"', "user_id", "email", "created_by"):
            assert private_value not in text


# 42: no Swiggy call is made anywhere in Campus Drops; no ordering/payment tool or table exists.
def test_no_swiggy_ordering_or_payment(client, campus, clock, monkeypatch, setup) -> None:
    # Fails the test if anything opens a Swiggy connection or calls a Swiggy tool.
    def forbidden(*args, **kwargs):
        raise AssertionError("Campus Drops must not call Swiggy")

    monkeypatch.setattr(SwiggyMcpClient, "__aenter__", forbidden)
    monkeypatch.setattr(SwiggyMcpClient, "call_tool", forbidden)
    op_headers, _, drop_id = setup
    join_as_new_students(client, campus, drop_id, 1)
    clock.advance(hours=1, minutes=1)
    assert client.post(f"{DROPS}/{drop_id}/finalize", headers=op_headers).json()["status"] == "locked"
    assert ALLOWED_TOOLS == {"search_restaurants", "get_restaurant_menu", "search_menu",
                             "get_addresses", "get_food_orders", "get_food_order_details"}
    assert not any(word in table for table in Base.metadata.tables for word in ("payment", "wallet", "order", "cart"))


# ---------- demo scripts ----------


PREDEFINED = ["Main Gate Pickup", "Hostel Common Pickup", "Academic Block Common Pickup"]


# 06A: the seed adds the three predefined points to the campus, active and clearly labelled; running it again
# adds nothing. By default it adds no Campus Drops and no participants.
def test_seed_adds_predefined_pickup_points(client, campus, db_session) -> None:
    from app.scripts.seed_campus_drops import seed_campus_drops

    first = seed_campus_drops(db_session, campus.slug, now=START)
    second = seed_campus_drops(db_session, campus.slug, now=START)
    assert first.startswith("Pickup points added: 3. Already present (left unchanged): 0.")
    assert second.startswith("Pickup points added: 0. Already present (left unchanged): 3.")
    points = db_session.scalars(select(CampusPickupPoint).where(CampusPickupPoint.campus_id == campus.id)
                                .order_by(CampusPickupPoint.created_at, CampusPickupPoint.name)).all()
    assert sorted(p.name for p in points) == sorted(PREDEFINED)
    assert all(p.is_active for p in points)
    assert all("Not approved by NSUT or Swiggy" in p.description and "approximate, unverified" in p.description
               for p in points)
    assert db_session.scalar(select(func.count()).select_from(CampusDrop)
                             .where(CampusDrop.campus_id == campus.id)) == 0


# 06A: an existing point with the same name (ignoring case and spaces) is kept exactly as it is, even if inactive.
def test_seed_preserves_existing_pickup_points(client, campus, db_session) -> None:
    from app.scripts.seed_campus_drops import seed_campus_drops

    mine = CampusPickupPoint(campus_id=campus.id, name="main  GATE pickup", normalized_name="main gate pickup",
                             description="Mine", latitude=1, longitude=2, is_active=False)
    unrelated = CampusPickupPoint(campus_id=campus.id, name="Library Pickup", normalized_name="library pickup",
                                  description="Other", latitude=3, longitude=4)
    db_session.add_all([mine, unrelated])
    db_session.flush()
    summary = seed_campus_drops(db_session, campus.slug, now=START)
    assert summary.startswith("Pickup points added: 2. Already present (left unchanged): 1.")
    assert "Inactive and left inactive: main  GATE pickup." in summary
    assert (mine.name, mine.description, float(mine.latitude), mine.is_active) == ("main  GATE pickup", "Mine", 1, False)
    assert (unrelated.description, unrelated.is_active) == ("Other", True)
    count = db_session.scalar(select(func.count()).select_from(CampusPickupPoint)
                              .where(CampusPickupPoint.campus_id == campus.id))
    assert count == 4


# 06A: only the chosen campus gets the points; an unknown campus slug changes nothing.
def test_seed_only_touches_the_chosen_campus(client, campus, db_session) -> None:
    from app.scripts.seed_campus_drops import seed_campus_drops

    elsewhere = other_campus(db_session)
    seed_campus_drops(db_session, campus.slug, now=START)
    on_other = select(func.count()).select_from(CampusPickupPoint).where(CampusPickupPoint.campus_id == elsewhere.id)
    assert db_session.scalar(on_other) == 0
    assert seed_campus_drops(db_session, "no-such-campus").startswith("Campus 'no-such-campus' not found")


# 06A: students see the three seeded points through GET /api/v1/campus/pickup-points, with the prototype notice.
def test_students_can_list_seeded_points(client, campus, db_session) -> None:
    from app.scripts.seed_campus_drops import seed_campus_drops

    seed_campus_drops(db_session, campus.slug, now=START)
    db_session.commit()
    headers, _ = student(client, campus)
    listed = client.get(POINTS, headers=headers)
    assert listed.status_code == 200
    body = listed.json()
    assert body["count"] == 3 and sorted(p["name"] for p in body["items"]) == sorted(PREDEFINED)
    assert all(p["is_active"] and "not a university-approved" in p["location_note"] for p in body["items"])


# 06A: an operator can create a Campus Drop at each of the three seeded points.
def test_operator_can_create_drops_at_seeded_points(client, campus, db_session, clock) -> None:
    from app.scripts.seed_campus_drops import seed_campus_drops

    seed_campus_drops(db_session, campus.slug, now=START)
    db_session.commit()
    op_headers = operator(client, campus, db_session)
    student_headers, _ = student(client, campus)
    for index, point in enumerate(client.get(POINTS, headers=student_headers).json()["items"]):
        drop_id = create_drop(client, op_headers, point["id"], restaurant_id=f"demo-rest-{index}")
        shown = client.get(f"{DROPS}/{drop_id}", headers=student_headers).json()
        assert shown["pickup_point"]["name"] == point["name"] and shown["status"] == "open"


# The optional demo drops are labelled, use the predefined points, are added once and create no demand.
def test_seed_demo_drops_only_when_asked(client, campus, db_session) -> None:
    from app.scripts.seed_campus_drops import seed_campus_drops

    first = seed_campus_drops(db_session, campus.slug, now=START, include_demo_drops=True)
    second = seed_campus_drops(db_session, campus.slug, now=START, include_demo_drops=True)
    assert "Demo Campus Drops added: 3. Demo menu dishes added: 12." in first
    assert "Demo Campus Drops added: 0. Demo menu dishes added: 0." in second
    drops = db_session.scalars(select(CampusDrop).where(CampusDrop.campus_id == campus.id)).all()
    assert {d.restaurant_source for d in drops} == {"demo"} and all("(Demo)" in d.title for d in drops)
    assert all(d.booking_cutoff > START for d in drops)
    point_names = {db_session.get(CampusPickupPoint, d.pickup_point_id).name for d in drops}
    assert point_names == set(PREDEFINED)
    joined = select(func.count()).select_from(CampusDropParticipant).where(
        CampusDropParticipant.campus_drop_id.in_([d.id for d in drops]))
    assert db_session.scalar(joined) == 0  # no fabricated demand
    dishes = db_session.scalars(select(CampusDropMenuItem).where(
        CampusDropMenuItem.campus_drop_id.in_([d.id for d in drops]))).all()
    assert len(dishes) == 12 and {d.data_source for d in dishes} == {"demo"}
    assert all("fictional price" in d.description for d in dishes)
    assert {(d.name, d.price_paise) for d in dishes} == {
        ("Paneer Roll", 8900), ("Veg Biryani", 12900), ("Chole Bhature", 9900), ("Veg Momos", 7900)}
    assert db_session.scalar(select(func.count()).select_from(CampusDropBasket)) == 0  # no fake baskets


# The seed's command line defaults to pickup points only.
def test_seed_command_line_defaults_to_points_only() -> None:
    from app.scripts.seed_campus_drops import _parse_args

    assert (_parse_args([]).with_demo_drops, _parse_args([]).campus_slug) == (False, "nsut")
    assert _parse_args(["--with-demo-drops"]).with_demo_drops is True


# The demo operator script refuses to do anything without explicit approval.
def test_demo_operator_requires_approval(monkeypatch) -> None:
    from app.scripts import create_demo_operator

    monkeypatch.setattr("sys.argv", ["create_demo_operator", "--email", "demo@example.com"])
    with pytest.raises(SystemExit, match="--i-approve"):
        create_demo_operator.main()
