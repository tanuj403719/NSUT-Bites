"""REAL simultaneous OTP requests (Task 09B), each with its own database connection, in an ISOLATED temporary
database (the same pattern as test_campus_drop_concurrency.py). Only that temporary database is dropped at the
end; the development database and real accounts are never touched. Emails go to a fake sender.
"""

import threading
import uuid
from collections import Counter
from collections.abc import Callable

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.engine import Engine, make_url
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import Base
from app.exceptions.auth_exceptions import EmailAlreadyRegisteredError
from app.exceptions.registration_exceptions import (
    ChallengeNotFoundError,
    IncorrectOtpError,
    OtpRateLimitedError,
    ResendCooldownError,
    TooManyOtpAttemptsError,
)
from app.models import Campus, PendingRegistration, User
from app.schemas.auth_schema import RegisterRequest
from app.services import registration_service
from app.services.registration_service import RegistrationService
from conftest import TEST_PASSWORD, FakeEmailSender

THREADS = 12


# Creates a temporary database with a unique name, builds the tables, and removes ONLY it afterwards.
@pytest.fixture(scope="module")
def isolated_engine() -> Engine:
    base_url = make_url(settings.DATABASE_URL)
    database_name = f"nsut_bites_otp_concurrency_{uuid.uuid4().hex[:8]}"
    admin_engine = create_engine(base_url.set(database="postgres"), isolation_level="AUTOCOMMIT")
    try:
        with admin_engine.connect() as connection:
            connection.execute(text(f'CREATE DATABASE "{database_name}"'))
    except SQLAlchemyError as error:
        admin_engine.dispose()
        pytest.skip(f"Could not create an isolated test database: {type(error).__name__}")
    engine = create_engine(base_url.set(database=database_name), pool_size=THREADS + 2, max_overflow=0)
    try:
        Base.metadata.create_all(engine)
        yield engine
    finally:
        engine.dispose()
        with admin_engine.connect() as connection:
            connection.execute(text(f'DROP DATABASE IF EXISTS "{database_name}" WITH (FORCE)'))
        admin_engine.dispose()


# Default limits for every test here.
@pytest.fixture(autouse=True)
def otp_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {"OTP_MAX_ATTEMPTS": 5, "OTP_RESEND_COOLDOWN_SECONDS": 60, "OTP_SENDS_PER_EMAIL_PER_WINDOW": 5,
                        "OTP_SENDS_PER_IP_PER_WINDOW": 1000, "OTP_FAILED_VERIFIES_PER_IP_PER_WINDOW": 1000,
                        "OTP_FAILED_VERIFIES_PER_EMAIL_PER_WINDOW": 1000, "OTP_MAX_SENDS_PER_CHALLENGE": 5}.items():
        monkeypatch.setattr(settings, name, value)


# Makes a campus in the isolated database and returns its slug.
def make_campus(engine: Engine) -> str:
    with Session(engine) as db:
        campus = Campus(name="OTP Campus", slug=f"otp-{uuid.uuid4().hex[:8]}", city="Delhi")
        db.add(campus)
        db.commit()
        return campus.slug


# Starts one sign-up in the isolated database and returns (challenge id, email, emailed code).
def start_signup(engine: Engine, sender: FakeEmailSender, slug: str, ip: str = "10.0.0.1") -> tuple[str, str, str]:
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    request = RegisterRequest(full_name="Fictional", email=email, password=TEST_PASSWORD, campus_slug=slug)
    with Session(engine) as db:
        answer = RegistrationService(db, sender, ip).start(request)
    return answer.challenge_id, email, sender.last_code(email)


# Runs `work` in THREADS threads that all start at the same moment, each with its own session/connection.
# Returns what each thread produced ("ok" or the error class name).
def run_together(engine: Engine, work: Callable[[RegistrationService], object], sender: FakeEmailSender) -> Counter:
    barrier = threading.Barrier(THREADS)
    results: list[str] = []
    lock = threading.Lock()

    # One thread: waits for the others, then runs the work once.
    def worker(index: int) -> None:
        with Session(engine) as db:
            service = RegistrationService(db, sender, f"10.0.1.{index}")
            barrier.wait()
            try:
                work(service)
                outcome = "ok"
            except Exception as error:  # the error type is the result we check
                outcome = type(error).__name__
        with lock:
            results.append(outcome)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(THREADS)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)
    return Counter(results)


# Many simultaneous verifies with the RIGHT code: exactly one account, the code is consumed once.
def test_concurrent_correct_verifies_create_one_user(isolated_engine: Engine) -> None:
    sender = FakeEmailSender()
    challenge_id, email, code = start_signup(isolated_engine, sender, make_campus(isolated_engine))
    outcome = run_together(isolated_engine, lambda service: service.verify(challenge_id, code), sender)
    assert outcome["ok"] == 1
    assert outcome[ChallengeNotFoundError.__name__] + outcome[EmailAlreadyRegisteredError.__name__] == THREADS - 1
    with Session(isolated_engine) as db:
        assert db.scalar(select(func.count()).select_from(User).where(User.email == email)) == 1
        assert db.scalar(select(func.count()).select_from(PendingRegistration).where(PendingRegistration.email == email)) == 0


# Many simultaneous WRONG codes cannot get more than OTP_MAX_ATTEMPTS guesses, and then even the right code fails.
def test_concurrent_wrong_codes_respect_attempt_limit(isolated_engine: Engine) -> None:
    sender = FakeEmailSender()
    challenge_id, email, code = start_signup(isolated_engine, sender, make_campus(isolated_engine))
    wrong = f"{(int(code) + 1) % 1_000_000:06d}"
    outcome = run_together(isolated_engine, lambda service: service.verify(challenge_id, wrong), sender)
    assert outcome[IncorrectOtpError.__name__] == 4  # attempts 1-4 say "wrong"; the 5th locks the challenge
    assert outcome[TooManyOtpAttemptsError.__name__] == THREADS - 4
    with Session(isolated_engine) as db:
        pending = db.scalar(select(PendingRegistration).where(PendingRegistration.challenge_id == challenge_id))
        assert pending.failed_attempts == 5  # exactly the limit, never more
        with pytest.raises(TooManyOtpAttemptsError):
            RegistrationService(db, sender, "10.0.0.9").verify(challenge_id, code)
        assert db.scalar(select(func.count()).select_from(User).where(User.email == email)) == 0


# Many simultaneous resends: only one passes the cooldown; the rest are refused.
def test_concurrent_resends_only_one_passes(isolated_engine: Engine, monkeypatch: pytest.MonkeyPatch) -> None:
    sender = FakeEmailSender()
    challenge_id, _, _ = start_signup(isolated_engine, sender, make_campus(isolated_engine))
    later = registration_service._utc_now() + registration_service.timedelta(seconds=61)
    monkeypatch.setattr(registration_service, "_utc_now", lambda: later)
    outcome = run_together(isolated_engine, lambda service: service.resend(challenge_id), sender)
    assert outcome == Counter({"ok": 1, ResendCooldownError.__name__: THREADS - 1})


# Many simultaneous sign-ups for ONE email: exactly OTP_SENDS_PER_EMAIL_PER_WINDOW get a code.
def test_concurrent_starts_respect_email_limit(isolated_engine: Engine) -> None:
    sender = FakeEmailSender()
    slug = make_campus(isolated_engine)
    email = f"{uuid.uuid4().hex[:10]}@example.com"
    request = RegisterRequest(full_name="Fictional", email=email, password=TEST_PASSWORD, campus_slug=slug)
    outcome = run_together(isolated_engine, lambda service: service.start(request), sender)
    assert outcome == Counter({"ok": 5, OtpRateLimitedError.__name__: THREADS - 5})
    assert sum(1 for sent in sender.sent if sent.to == email) == 5
