"""REAL simultaneous joins, with independent database connections, in an ISOLATED temporary database.

The normal tests keep everything inside one rolled-back transaction, which other connections cannot see.
Here, a brand-new database with a random name is created, the tables are built in it, many threads (each
with its own connection) join the same drop at the same moment, and finally ONLY that temporary database
is dropped. The real development database and real student records are never touched.
"""

import threading
import time
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import Base
from app.exceptions.campus_drop_exceptions import BookingClosedError, CampusDropFullError
from app.models import (
    Campus,
    CampusDrop,
    CampusDropBasket,
    CampusDropBasketItem,
    CampusDropMenuItem,
    CampusDropParticipant,
    CampusPickupPoint,
    User,
)
from app.repositories.campus_drop_basket_repository import CampusDropBasketRepository
from app.repositories.campus_drop_menu_repository import CampusDropMenuRepository
from app.repositories.campus_drop_participant_repository import CampusDropParticipantRepository
from app.repositories.campus_drop_repository import CampusDropRepository
from app.repositories.campus_pickup_point_repository import CampusPickupPointRepository
from app.schemas.campus_drop_basket_schema import BasketConfirmRequest, BasketReplaceRequest
from app.services import campus_drop_service
from app.services.campus_actor import CampusActor
from app.services.campus_drop_basket_service import CampusDropBasketService
from app.services.campus_drop_service import CampusDropService


# Creates a temporary database with a unique name, builds the tables, and removes it afterwards.
@pytest.fixture(scope="module")
def isolated_engine() -> Engine:
    base_url = make_url(settings.DATABASE_URL)
    database_name = f"nsut_bites_concurrency_{uuid.uuid4().hex[:8]}"
    admin_engine = create_engine(base_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{database_name}"'))
    except SQLAlchemyError as error:
        admin_engine.dispose()
        pytest.skip(f"Could not create an isolated test database: {type(error).__name__}")
    engine = create_engine(base_url.set(database=database_name), pool_size=25, max_overflow=0)
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin_engine.connect() as connection:  # removes ONLY the database this fixture created
            connection.execute(text(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)'))
        admin_engine.dispose()


# Builds a campus, a pickup point, one open drop and `students` fictional students in the isolated database.
def build_world(engine: Engine, capacity: int, students: int) -> tuple[uuid.UUID, uuid.UUID, list[uuid.UUID]]:
    with Session(engine) as db:
        campus = Campus(name="Concurrency Campus", slug=f"cc-{uuid.uuid4().hex[:8]}", city="Delhi")
        db.add(campus)
        db.flush()
        point = CampusPickupPoint(campus_id=campus.id, name="Gate", normalized_name=f"gate {uuid.uuid4().hex}",
                                  latitude=28, longitude=77)
        users = [User(campus_id=campus.id, full_name="Fictional", email=f"{uuid.uuid4().hex}@example.com",
                      password_hash="not-a-real-hash") for _ in range(students)]
        db.add_all([point, *users])
        db.flush()
        now = datetime.now(timezone.utc)
        drop = CampusDrop(campus_id=campus.id, pickup_point_id=point.id, restaurant_id=uuid.uuid4().hex,
                          restaurant_name="Demo Kitchen", restaurant_source="demo", title="Race test",
                          booking_cutoff=now + timedelta(hours=1), pickup_start=now + timedelta(hours=2),
                          pickup_end=now + timedelta(hours=3), target_participants=1, capacity=capacity)
        db.add(drop)
        db.commit()
        return campus.id, drop.id, [user.id for user in users]


# Builds the real service for one student, on its own connection.
def service_for(db: Session, campus_id: uuid.UUID, user_id: uuid.UUID) -> CampusDropService:
    actor = CampusActor(user_id=user_id, campus_id=campus_id, role="student")
    return CampusDropService(
        CampusDropRepository(db), CampusDropParticipantRepository(db), CampusPickupPointRepository(db), actor,
        CampusDropBasketRepository(db),
    )


# Starts one thread per student; all wait at a barrier and then join at the same moment.
# Returns one result per thread: "joined", "full" or the unexpected error.
def join_simultaneously(engine: Engine, campus_id, drop_id, user_ids: list[uuid.UUID]) -> list[str]:
    barrier = threading.Barrier(len(user_ids))
    results: list[str] = []
    lock = threading.Lock()

    # One student's attempt, on its own database connection.
    def attempt(user_id: uuid.UUID) -> None:
        with Session(engine) as db:
            service = service_for(db, campus_id, user_id)
            barrier.wait()
            try:
                service.join(drop_id)
                outcome = "joined"
            except CampusDropFullError:
                outcome = "full"
            except Exception as error:  # recorded so the test fails with the reason
                outcome = repr(error)
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=attempt, args=(user_id,)) for user_id in user_ids]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return results


# Counts the students currently in the drop.
def joined_count(engine: Engine, drop_id: uuid.UUID) -> int:
    with Session(engine) as db:
        return db.scalar(select(func.count()).select_from(CampusDropParticipant).where(
            CampusDropParticipant.campus_drop_id == drop_id, CampusDropParticipant.status == "joined"))


# Makes every capacity check pause briefly after counting, so without the row lock all threads
# would see "a place is free" and overfill the drop. With the lock they must take turns.
@pytest.fixture()
def slow_count(monkeypatch) -> None:
    original = CampusDropParticipantRepository.count_joined

    # Counts as usual, then waits a little (widens the race window).
    def count_then_pause(self, drop_id):
        count = original(self, drop_id)
        time.sleep(0.05)
        return count

    monkeypatch.setattr(CampusDropParticipantRepository, "count_joined", count_then_pause)


# 36: 12 students race for 3 places: exactly 3 join, 9 are told the drop is full.
def test_simultaneous_joins_never_exceed_capacity(isolated_engine, slow_count) -> None:
    campus_id, drop_id, students = build_world(isolated_engine, capacity=3, students=12)
    results = join_simultaneously(isolated_engine, campus_id, drop_id, students)
    assert sorted(results) == ["full"] * 9 + ["joined"] * 3
    assert joined_count(isolated_engine, drop_id) == 3


# The task's example: capacity 10, 9 already joined, two students join at the same moment -> exactly one wins.
def test_last_place_goes_to_exactly_one(isolated_engine, slow_count) -> None:
    campus_id, drop_id, students = build_world(isolated_engine, capacity=10, students=11)
    for user_id in students[:9]:
        with Session(isolated_engine) as db:
            service_for(db, campus_id, user_id).join(drop_id)
    results = join_simultaneously(isolated_engine, campus_id, drop_id, students[9:])
    assert sorted(results) == ["full", "joined"]
    assert joined_count(isolated_engine, drop_id) == 10


# The same student sending 5 join requests at once still holds exactly one place (one row).
def test_same_student_simultaneous_joins(isolated_engine, slow_count) -> None:
    campus_id, drop_id, (student,) = build_world(isolated_engine, capacity=5, students=1)
    results = join_simultaneously(isolated_engine, campus_id, drop_id, [student] * 5)
    assert results == ["joined"] * 5
    with Session(isolated_engine) as db:
        rows = db.scalar(select(func.count()).select_from(CampusDropParticipant).where(
            CampusDropParticipant.campus_drop_id == drop_id))
    assert rows == 1 and joined_count(isolated_engine, drop_id) == 1



# ---------- 28: a basket update racing the drop's finalization (Task 07) ----------

# Each thread can use its own clock (a student just before the cutoff, the operator just after it).
thread_clock = threading.local()


# Returns this thread's test time, or the real time if the thread did not set one.
def _thread_now() -> datetime:
    return getattr(thread_clock, "now", None) or datetime.now(timezone.utc)


# Builds the basket service for one user on its own connection.
def basket_service_for(db: Session, campus_id: uuid.UUID, user_id: uuid.UUID) -> CampusDropBasketService:
    actor = CampusActor(user_id=user_id, campus_id=campus_id, role="student")
    return CampusDropBasketService(
        CampusDropRepository(db), CampusDropParticipantRepository(db), CampusDropMenuRepository(db),
        CampusDropBasketRepository(db), actor,
    )


# Two students join, each saves 1 dish (8900 paise) and confirms; returns ids, the dish and the cutoff.
def build_basket_world(engine: Engine) -> tuple[uuid.UUID, uuid.UUID, list[uuid.UUID], uuid.UUID, uuid.UUID, datetime]:
    campus_id, drop_id, students = build_world(engine, capacity=5, students=2)
    with Session(engine) as db:
        dish = CampusDropMenuItem(campus_drop_id=drop_id, name="Paneer Roll", price_paise=8900,
                                  data_source="demo")
        operator_user = User(campus_id=campus_id, full_name="Fictional Operator", role="operator",
                             email=f"{uuid.uuid4().hex}@example.com", password_hash="not-a-real-hash")
        db.add_all([dish, operator_user])
        db.commit()
        dish_id, operator_id = dish.id, operator_user.id
        cutoff = db.get(CampusDrop, drop_id).booking_cutoff
    for user_id in students:
        with Session(engine) as db:
            service_for(db, campus_id, user_id).join(drop_id)
        with Session(engine) as db:
            baskets = basket_service_for(db, campus_id, user_id)
            baskets.replace_basket(drop_id, BasketReplaceRequest(items=[{"menu_item_id": dish_id, "quantity": 1}]))
            baskets.confirm_basket(drop_id, BasketConfirmRequest(confirm_simulation=True))
    return campus_id, drop_id, students, dish_id, operator_id, cutoff


# Reads every basket of the drop as (status, quantity, delivery share), keyed by student.
def basket_state(engine: Engine, drop_id: uuid.UUID) -> dict[uuid.UUID, tuple[str, int, int | None]]:
    with Session(engine) as db:
        rows = db.execute(
            select(CampusDropParticipant.user_id, CampusDropBasket.status, CampusDropBasketItem.quantity,
                   CampusDropBasket.delivery_share_paise)
            .join(CampusDropBasket, CampusDropBasket.participant_id == CampusDropParticipant.id)
            .join(CampusDropBasketItem, CampusDropBasketItem.basket_id == CampusDropBasket.id)
            .where(CampusDropParticipant.campus_drop_id == drop_id)
        ).all()
    return {user_id: (status, quantity, share) for user_id, status, quantity, share in rows}


# Pauses the first matching call in a marked thread, after the drop row lock is already held,
# and tells the other thread (via `lock_held`) that it may start now.
def pause_inside(monkeypatch, cls, method_name: str, lock_held: threading.Event) -> None:
    original = getattr(cls, method_name)

    # Runs the real method; in the marked thread, signals and holds the lock a little longer.
    def paused(self, *args, **kwargs):
        result = original(self, *args, **kwargs)
        if getattr(thread_clock, "pause_here", False) and not lock_held.is_set():
            lock_held.set()
            time.sleep(0.5)
        return result

    monkeypatch.setattr(cls, method_name, paused)


# Runs `first` (which holds the drop lock for 0.5 s) and then `second` while the lock is held.
# Returns each thread's outcome and how long `second` took.
def race(first, second, lock_held: threading.Event) -> tuple[dict[str, str], float]:
    outcomes: dict[str, str] = {}
    timing: dict[str, float] = {}

    # Runs one side and records "ok", the reason code, or the unexpected error.
    def run(name: str, call, wait_for_lock: bool) -> None:
        if wait_for_lock:
            assert lock_held.wait(timeout=10), "the first request never took the lock"
        started = time.monotonic()
        try:
            call()
            outcomes[name] = "ok"
        except BookingClosedError as error:
            outcomes[name] = error.code
        except Exception as error:  # recorded so the test fails with the reason
            outcomes[name] = repr(error)
        timing[name] = time.monotonic() - started

    threads = [threading.Thread(target=run, args=("first", first, False)),
               threading.Thread(target=run, args=("second", second, True))]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return outcomes, timing["second"]


# 28a: a student edits a confirmed basket just before the cutoff while the operator finalizes just after it.
# The edit holds the drop lock first, so finalization WAITS, then sees the edited (draft again) basket:
# it is not billed, and the other student's basket carries the whole fee. No lost or half-applied change.
def test_basket_update_then_finalization(isolated_engine, monkeypatch) -> None:
    monkeypatch.setattr(campus_drop_service, "_utc_now", _thread_now)
    campus_id, drop_id, (editor, other), dish_id, operator_id, cutoff = build_basket_world(isolated_engine)
    lock_held = threading.Event()
    pause_inside(monkeypatch, CampusDropParticipantRepository, "get", lock_held)

    # The student's edit (3 dishes instead of 1), 1 second before the cutoff.
    def edit() -> None:
        thread_clock.now, thread_clock.pause_here = cutoff - timedelta(seconds=1), True
        with Session(isolated_engine) as db:
            basket_service_for(db, campus_id, editor).replace_basket(
                drop_id, BasketReplaceRequest(items=[{"menu_item_id": dish_id, "quantity": 3}]))

    # The operator's finalization, 1 second after the cutoff.
    def finalize() -> None:
        thread_clock.now, thread_clock.pause_here = cutoff + timedelta(seconds=1), False
        with Session(isolated_engine) as db:
            actor = CampusActor(user_id=operator_id, campus_id=campus_id, role="operator")
            CampusDropService(CampusDropRepository(db), CampusDropParticipantRepository(db),
                              CampusPickupPointRepository(db), actor, CampusDropBasketRepository(db)).finalize(drop_id)

    outcomes, finalize_seconds = race(edit, finalize, lock_held)
    assert outcomes == {"first": "ok", "second": "ok"}
    assert finalize_seconds >= 0.3  # finalization really waited for the edit's row lock
    state = basket_state(isolated_engine, drop_id)
    assert state[editor] == ("draft", 3, None)
    assert state[other] == ("finalized", 1, 6000)
    with Session(isolated_engine) as db:
        assert db.get(CampusDrop, drop_id).finalized_basket_count == 1


# 28b: the operator finalizes first (holding the drop lock) while the student tries to edit just before the
# cutoff. The edit WAITS, then is refused because the drop is now locked; the frozen bills are unchanged.
def test_finalization_then_basket_update(isolated_engine, monkeypatch) -> None:
    monkeypatch.setattr(campus_drop_service, "_utc_now", _thread_now)
    campus_id, drop_id, (editor, other), dish_id, operator_id, cutoff = build_basket_world(isolated_engine)
    lock_held = threading.Event()
    pause_inside(monkeypatch, CampusDropParticipantRepository, "count_joined", lock_held)

    # The operator's finalization, 1 second after the cutoff (pauses while holding the lock).
    def finalize() -> None:
        thread_clock.now, thread_clock.pause_here = cutoff + timedelta(seconds=1), True
        with Session(isolated_engine) as db:
            actor = CampusActor(user_id=operator_id, campus_id=campus_id, role="operator")
            CampusDropService(CampusDropRepository(db), CampusDropParticipantRepository(db),
                              CampusPickupPointRepository(db), actor, CampusDropBasketRepository(db)).finalize(drop_id)

    # The student's edit, 1 second before the cutoff (by their clock), sent while finalization holds the lock.
    def edit() -> None:
        thread_clock.now, thread_clock.pause_here = cutoff - timedelta(seconds=1), False
        with Session(isolated_engine) as db:
            basket_service_for(db, campus_id, editor).replace_basket(
                drop_id, BasketReplaceRequest(items=[{"menu_item_id": dish_id, "quantity": 3}]))

    outcomes, edit_seconds = race(finalize, edit, lock_held)
    assert outcomes == {"first": "ok", "second": "DROP_LOCKED"}
    assert edit_seconds >= 0.3  # the edit really waited for finalization's row lock
    state = basket_state(isolated_engine, drop_id)
    assert state[editor] == ("finalized", 1, 3000) and state[other] == ("finalized", 1, 3000)
    assert sum(share for _, _, share in state.values()) == 6000
