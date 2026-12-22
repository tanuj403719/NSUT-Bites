import re
import uuid
from collections.abc import Generator

import pytest
from pydantic import SecretStr
from sqlalchemy.orm import Session

from fastapi.testclient import TestClient

from app.core.config import settings
from app.core.database import engine, get_db
from app.dependencies.email import get_email_sender
from app.integrations.email.base import EmailDeliveryError, OutgoingEmail
from app.main import app
from app.models import Campus

TEST_PASSWORD = "correct-horse-battery-staple"


# Gives each test a session inside a transaction that is always rolled back,
# so no test data is ever saved in the database.
@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    connection = engine.connect()
    outer_transaction = connection.begin()
    # create_savepoint lets session.rollback() undo one failed statement only.
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_transaction.rollback()
        connection.close()


# Creates a temporary campus (rolled back after the test).
@pytest.fixture()
def campus(db_session: Session) -> Campus:
    new_campus = Campus(
        name="Test Campus", slug=f"test-{uuid.uuid4().hex[:8]}", city="Delhi"
    )
    db_session.add(new_campus)
    db_session.flush()
    return new_campus


# A test web client whose database session is the rolled-back test session.
# Service commits only release a savepoint, so nothing escapes the test.
@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()


# A pretend email sender for tests: it records emails instead of sending them, and can be told to fail.
# No real email is ever sent by the test suite.
class FakeEmailSender:
    # Starts with no sent emails and no failure.
    def __init__(self) -> None:
        self.sent: list[OutgoingEmail] = []
        self.fail_with: EmailDeliveryError | None = None
        self.is_configured = True

    # Records the email, or raises the prepared delivery error.
    def send(self, email: OutgoingEmail) -> None:
        if self.fail_with is not None:
            raise self.fail_with
        self.sent.append(email)

    # Returns the six-digit code from the newest email sent to this address (fails if there is none).
    def last_code(self, to: str) -> str:
        for email in reversed(self.sent):
            if email.to == to:
                found = re.search(r"\b(\d{6})\b", email.text)
                assert found, "the newest email to this address carries no code"
                return found.group(1)
        raise AssertionError(f"no email was sent to {to}")


# Every test gets a fake email sender and a test-only OTP secret (never the real .env values).
@pytest.fixture(autouse=True)
def fake_email(monkeypatch: pytest.MonkeyPatch) -> Generator[FakeEmailSender, None, None]:
    sender = FakeEmailSender()
    monkeypatch.setattr(settings, "EMAIL_OTP_SECRET", SecretStr("test-only-otp-secret-" + "x" * 32))
    app.dependency_overrides[get_email_sender] = lambda: sender
    yield sender
    app.dependency_overrides.pop(get_email_sender, None)


# Creates a verified student through the real flow (start -> emailed code -> verify) and returns the
# verify answer (access_token, expires_in, user).
def register_verified(client: TestClient, campus: Campus, email: str | None = None,
                      password: str = TEST_PASSWORD, full_name: str = "Test Student") -> dict:
    email = email or f"{uuid.uuid4().hex[:8]}@example.com"
    started = client.post("/api/v1/auth/register/start", json={
        "full_name": full_name, "email": email, "password": password, "campus_slug": campus.slug})
    assert started.status_code == 202, started.text
    sender = app.dependency_overrides[get_email_sender]()
    code = sender.last_code(started.json()["email"])
    verified = client.post("/api/v1/auth/register/verify", json={"challenge_id": started.json()["challenge_id"], "otp": code})
    assert verified.status_code == 201, verified.text
    return verified.json()
