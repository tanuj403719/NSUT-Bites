"""Task 09B phase 2: email one-time-code (OTP) registration.

Every email goes to the FakeEmailSender from conftest.py: nothing is really sent. The clock is moved by
replacing registration_service._utc_now, so no test waits for minutes to pass.
"""

import logging
import re
import smtplib
import uuid
from datetime import datetime, timedelta, timezone

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.otp import digest_otp, generate_otp, otp_matches
from app.integrations.email.base import EmailDeliveryError, OutgoingEmail
from app.integrations.email.factory import build_email_sender
from app.integrations.email.smtp_sender import SmtpEmailSender, UnconfiguredEmailSender
from app.models import AuthRateEvent, Campus, PendingRegistration, User
from app.services import registration_service
from app.services.registration_service import RegistrationService
from conftest import TEST_PASSWORD, FakeEmailSender

START = "/api/v1/auth/register/start"
VERIFY = "/api/v1/auth/register/verify"
RESEND = "/api/v1/auth/register/resend"


# A clock the tests can move forward.
class Clock:
    # Starts at the real current time.
    def __init__(self) -> None:
        self.now = datetime.now(timezone.utc)

    # Moves time forward.
    def advance(self, **delta: float) -> None:
        self.now += timedelta(**delta)


# Makes the registration service read time from a test clock.
@pytest.fixture()
def clock(monkeypatch: pytest.MonkeyPatch) -> Clock:
    test_clock = Clock()
    monkeypatch.setattr(registration_service, "_utc_now", lambda: test_clock.now)
    return test_clock


# Fixed limits for every test in this file (the documented defaults).
@pytest.fixture(autouse=True)
def otp_limits(monkeypatch: pytest.MonkeyPatch) -> None:
    for name, value in {
        "OTP_EXPIRY_MINUTES": 10, "OTP_MAX_ATTEMPTS": 5, "OTP_RESEND_COOLDOWN_SECONDS": 60,
        "OTP_MAX_SENDS_PER_CHALLENGE": 5, "OTP_CHALLENGE_LIFETIME_MINUTES": 60, "OTP_RATE_WINDOW_MINUTES": 60,
        "OTP_SENDS_PER_EMAIL_PER_WINDOW": 5, "OTP_SENDS_PER_IP_PER_WINDOW": 20,
        "OTP_FAILED_VERIFIES_PER_EMAIL_PER_WINDOW": 10, "OTP_FAILED_VERIFIES_PER_IP_PER_WINDOW": 30,
    }.items():
        monkeypatch.setattr(settings, name, value)


# A registration body for a new random email.
def body(campus: Campus, email: str | None = None) -> dict:
    return {"full_name": "Test Student", "email": email or f"{uuid.uuid4().hex[:8]}@example.com",
            "password": TEST_PASSWORD, "campus_slug": campus.slug}


# Starts a sign-up and returns (challenge answer, code that was emailed).
def start(client: TestClient, campus: Campus, sender: FakeEmailSender, email: str | None = None) -> tuple[dict, str]:
    response = client.post(START, json=body(campus, email))
    assert response.status_code == 202, response.text
    data = response.json()
    return data, sender.last_code(data["email"])


# A six-digit code that is certainly not the right one.
def wrong(code: str) -> str:
    return f"{(int(code) + 1) % 1_000_000:06d}"


# Counts users with this email.
def users_with(db: Session, email: str) -> int:
    return db.scalar(select(func.count()).select_from(User).where(User.email == email))


# ---------- start ----------


# Start creates NO user and NO token, returns no code, stores only a digest and a hash, and emails the code.
def test_start_creates_no_user_and_stores_no_secrets(client, campus, fake_email, db_session) -> None:
    data, code = start(client, campus, fake_email)
    assert set(data) == {"challenge_id", "email", "expires_in", "resend_available_in", "resends_left"}
    assert code not in str(data) and "access_token" not in data
    assert 590 <= data["expires_in"] <= 600 and data["resend_available_in"] >= 59 and data["resends_left"] == 4
    assert users_with(db_session, data["email"]) == 0
    pending = db_session.scalar(select(PendingRegistration).where(PendingRegistration.challenge_id == data["challenge_id"]))
    assert len(pending.otp_digest) == 64 and code not in pending.otp_digest
    assert pending.password_hash.startswith("$argon2") and TEST_PASSWORD not in pending.password_hash
    assert pending.failed_attempts == 0 and pending.send_count == 1
    assert "expires in 10 minutes" in fake_email.sent[-1].text


# Codes are six digits from `secrets`, and each digest is bound to its challenge AND its email.
def test_code_format_and_binding() -> None:
    codes = {generate_otp() for _ in range(200)}
    assert all(re.fullmatch(r"\d{6}", code) for code in codes) and len(codes) > 150
    digest = digest_otp("s" * 40, "challenge-a", "a@example.com", "123456")
    assert otp_matches("s" * 40, "challenge-a", "a@example.com", "123456", digest)
    assert not otp_matches("s" * 40, "challenge-b", "a@example.com", "123456", digest)
    assert not otp_matches("s" * 40, "challenge-a", "b@example.com", "123456", digest)
    assert not otp_matches("t" * 40, "challenge-a", "a@example.com", "123456", digest)


# ---------- verify ----------


# The right code creates ONE verified student and returns a working token; the challenge is consumed.
def test_verify_success_creates_verified_student(client, campus, fake_email, db_session) -> None:
    data, code = start(client, campus, fake_email)
    response = client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": code})
    assert response.status_code == 201
    result = response.json()
    user = result["user"]
    assert (user["is_email_verified"], user["is_campus_verified"], user["is_active"], user["role"]) == (True, False, True, "student")
    me = client.get("/api/v1/users/me", headers={"Authorization": f"Bearer {result['access_token']}"})
    assert me.status_code == 200 and me.json()["email"] == data["email"]
    assert users_with(db_session, data["email"]) == 1
    assert db_session.scalar(select(func.count()).select_from(PendingRegistration).where(
        PendingRegistration.email == data["email"])) == 0


# A replayed code (same challenge again) is refused and never makes a second account.
def test_replayed_code_refused(client, campus, fake_email, db_session) -> None:
    data, code = start(client, campus, fake_email)
    assert client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": code}).status_code == 201
    replay = client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": code})
    assert replay.status_code == 410 and replay.json()["detail"]["code"] == "OTP_CHALLENGE_INVALID"
    assert users_with(db_session, data["email"]) == 1


# A wrong code is refused with the tries left, and creates no user.
def test_wrong_code_refused(client, campus, fake_email, db_session) -> None:
    data, code = start(client, campus, fake_email)
    response = client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": wrong(code)})
    assert response.status_code == 400
    assert response.json()["detail"] == {"code": "OTP_INCORRECT", "message": "That code isn't right. 4 tries left.", "attempts_left": 4}
    assert users_with(db_session, data["email"]) == 0


# Missing or malformed codes are rejected by validation and create no user.
@pytest.mark.parametrize("payload", [{}, {"otp": ""}, {"otp": "12345"}, {"otp": "1234567"}, {"otp": "12a456"}, {"otp": None}])
def test_missing_or_malformed_code(client, campus, fake_email, db_session, payload) -> None:
    data, _ = start(client, campus, fake_email)
    response = client.post(VERIFY, json={"challenge_id": data["challenge_id"], **payload})
    assert response.status_code == 422
    assert users_with(db_session, data["email"]) == 0


# An unknown challenge id is refused like a used one.
def test_unknown_challenge(client) -> None:
    response = client.post(VERIFY, json={"challenge_id": "x" * 43, "otp": "123456"})
    assert response.status_code == 410


# A code from one sign-up does not work for another sign-up (it is bound to its challenge).
def test_code_does_not_work_on_other_challenge(client, campus, fake_email, db_session) -> None:
    first, first_code = start(client, campus, fake_email)
    second, second_code = start(client, campus, fake_email)
    if first_code == second_code:  # one-in-a-million coincidence: the binding is tested in test_code_format_and_binding
        pytest.skip("both random codes happened to be equal")
    response = client.post(VERIFY, json={"challenge_id": second["challenge_id"], "otp": first_code})
    assert response.status_code == 400
    assert users_with(db_session, second["email"]) == 0


# An expired code is refused (and creates nothing); a new code from a resend then works.
def test_expired_code(client, campus, fake_email, db_session, clock) -> None:
    data, code = start(client, campus, fake_email)
    clock.advance(minutes=10, seconds=1)
    expired = client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": code})
    assert expired.status_code == 400 and expired.json()["detail"]["code"] == "OTP_EXPIRED"
    assert users_with(db_session, data["email"]) == 0
    assert client.post(RESEND, json={"challenge_id": data["challenge_id"]}).status_code == 200
    new_code = fake_email.last_code(data["email"])
    assert client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": new_code}).status_code == 201


# After OTP_MAX_ATTEMPTS wrong codes the sign-up is locked: even the right code and a resend are refused.
def test_attempt_limit_locks_challenge(client, campus, fake_email, db_session, clock) -> None:
    data, code = start(client, campus, fake_email)
    answers = [client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": wrong(code)}) for _ in range(5)]
    assert [a.status_code for a in answers] == [400, 400, 400, 400, 429]
    assert answers[-1].json()["detail"]["code"] == "OTP_TOO_MANY_ATTEMPTS"
    right = client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": code})
    assert right.status_code == 429
    clock.advance(seconds=61)
    assert client.post(RESEND, json={"challenge_id": data["challenge_id"]}).status_code == 429
    assert users_with(db_session, data["email"]) == 0


# ---------- resend ----------


# A resend inside the cooldown is refused with Retry-After; after it, a new code replaces the old one.
def test_resend_cooldown_and_old_code_invalidated(client, campus, fake_email, clock) -> None:
    data, old_code = start(client, campus, fake_email)
    early = client.post(RESEND, json={"challenge_id": data["challenge_id"]})
    assert early.status_code == 429 and early.json()["detail"]["code"] == "OTP_RESEND_COOLDOWN"
    assert 1 <= int(early.headers["retry-after"]) <= 60
    clock.advance(seconds=61)
    resent = client.post(RESEND, json={"challenge_id": data["challenge_id"]})
    assert resent.status_code == 200 and resent.json()["resends_left"] == 3
    new_code = fake_email.last_code(data["email"])
    if new_code != old_code:
        stale = client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": old_code})
        assert stale.status_code == 400  # the previous code stopped working
    assert client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": new_code}).status_code == 201


# A resend never resets the wrong-code count: 3 wrong, resend, 2 wrong = locked.
def test_resend_does_not_reset_attempts(client, campus, fake_email, clock) -> None:
    data, code = start(client, campus, fake_email)
    for _ in range(3):
        client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": wrong(code)})
    clock.advance(seconds=61)
    assert client.post(RESEND, json={"challenge_id": data["challenge_id"]}).status_code == 200
    code = fake_email.last_code(data["email"])
    client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": wrong(code)})
    last = client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": wrong(code)})
    assert last.status_code == 429 and last.json()["detail"]["code"] == "OTP_TOO_MANY_ATTEMPTS"


# One sign-up may send OTP_MAX_SENDS_PER_CHALLENGE codes in total.
def test_resend_limit_per_challenge(client, campus, fake_email, clock) -> None:
    data, _ = start(client, campus, fake_email)
    for _ in range(4):
        clock.advance(seconds=61)
        assert client.post(RESEND, json={"challenge_id": data["challenge_id"]}).status_code == 200
    clock.advance(seconds=61)
    refused = client.post(RESEND, json={"challenge_id": data["challenge_id"]})
    assert refused.status_code == 429 and refused.json()["detail"]["code"] == "OTP_RATE_LIMITED"


# ---------- abuse limits per email and per IP ----------


# A sixth code for the same email within the window is refused (new challenges do not reset it); later it works.
def test_send_limit_per_email(client, campus, fake_email, clock) -> None:
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    for _ in range(5):
        start(client, campus, fake_email, email)
    refused = client.post(START, json=body(campus, email))
    assert refused.status_code == 429 and refused.json()["detail"]["code"] == "OTP_RATE_LIMITED"
    assert 3500 <= int(refused.headers["retry-after"]) <= 3600
    clock.advance(minutes=61)
    assert client.post(START, json=body(campus, email)).status_code == 202


# Codes sent through resends count towards the same per-email limit.
def test_resends_count_towards_email_limit(client, campus, fake_email, clock) -> None:
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    data, _ = start(client, campus, fake_email, email)
    for _ in range(4):
        clock.advance(seconds=61)
        assert client.post(RESEND, json={"challenge_id": data["challenge_id"]}).status_code == 200
    assert client.post(START, json=body(campus, email)).status_code == 429


# One client IP may send only OTP_SENDS_PER_IP_PER_WINDOW codes, whatever the email.
def test_send_limit_per_ip(client, campus, fake_email, monkeypatch) -> None:
    monkeypatch.setattr(settings, "OTP_SENDS_PER_IP_PER_WINDOW", 3)
    for _ in range(3):
        start(client, campus, fake_email)
    refused = client.post(START, json=body(campus))
    assert refused.status_code == 429 and refused.json()["detail"]["code"] == "OTP_RATE_LIMITED"


# Wrong codes are also limited per IP across many sign-ups (a fresh challenge does not give fresh guesses).
def test_failed_verify_limit_per_ip(client, campus, fake_email, monkeypatch) -> None:
    monkeypatch.setattr(settings, "OTP_FAILED_VERIFIES_PER_IP_PER_WINDOW", 3)
    codes = [start(client, campus, fake_email) for _ in range(2)]
    for data, code in codes:
        client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": wrong(code)})
    data, code = codes[1]
    client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": wrong(code)})
    blocked = client.post(VERIFY, json={"challenge_id": codes[0][0]["challenge_id"], "otp": codes[0][1]})
    assert blocked.status_code == 429 and blocked.json()["detail"]["code"] == "OTP_RATE_LIMITED"


# Wrong codes are limited per email across sign-ups too.
def test_failed_verify_limit_per_email(client, campus, fake_email, monkeypatch, clock) -> None:
    monkeypatch.setattr(settings, "OTP_FAILED_VERIFIES_PER_EMAIL_PER_WINDOW", 2)
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    first, first_code = start(client, campus, fake_email, email)
    client.post(VERIFY, json={"challenge_id": first["challenge_id"], "otp": wrong(first_code)})
    client.post(VERIFY, json={"challenge_id": first["challenge_id"], "otp": wrong(first_code)})
    second, second_code = start(client, campus, fake_email, email)
    blocked = client.post(VERIFY, json={"challenge_id": second["challenge_id"], "otp": second_code})
    assert blocked.status_code == 429


# ---------- email delivery ----------


# If the email cannot be sent, the answer says so, and no pending sign-up and no user are left behind.
def test_failed_delivery_creates_nothing(client, campus, fake_email, db_session) -> None:
    fake_email.fail_with = EmailDeliveryError("SMTP delivery failed (SMTPServerDisconnected)")
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    response = client.post(START, json=body(campus, email))
    assert response.status_code == 503 and response.json()["detail"]["code"] == "EMAIL_DELIVERY_FAILED"
    assert users_with(db_session, email) == 0
    assert db_session.scalar(select(func.count()).select_from(PendingRegistration).where(PendingRegistration.email == email)) == 0


# A failed resend creates no user either (the previous code is already invalid).
def test_failed_resend_creates_nothing(client, campus, fake_email, db_session, clock) -> None:
    data, _ = start(client, campus, fake_email)
    clock.advance(seconds=61)
    fake_email.fail_with = EmailDeliveryError("SMTP delivery failed (TimeoutError)")
    response = client.post(RESEND, json={"challenge_id": data["challenge_id"]})
    assert response.status_code == 503 and response.json()["detail"]["code"] == "EMAIL_DELIVERY_FAILED"
    assert users_with(db_session, data["email"]) == 0


# Without SMTP (or without EMAIL_OTP_SECRET) registration is refused and nothing is written or "sent".
def test_unconfigured_email_refuses(client, campus, db_session, monkeypatch) -> None:
    from app.dependencies.email import get_email_sender
    from app.main import app

    app.dependency_overrides[get_email_sender] = lambda: UnconfiguredEmailSender()
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    response = client.post(START, json=body(campus, email))
    assert response.status_code == 503 and response.json()["detail"]["code"] == "EMAIL_VERIFICATION_UNAVAILABLE"
    monkeypatch.setattr(settings, "EMAIL_OTP_SECRET", None)
    app.dependency_overrides[get_email_sender] = lambda: FakeEmailSender()
    assert client.post(START, json=body(campus, email)).status_code == 503
    assert db_session.scalar(select(func.count()).select_from(PendingRegistration).where(PendingRegistration.email == email)) == 0


# The code never appears in logs or in API answers, only in the email.
def test_code_not_in_logs(client, campus, fake_email, caplog) -> None:
    with caplog.at_level(logging.DEBUG):
        data, code = start(client, campus, fake_email)
        bad = client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": wrong(code)})
        good = client.post(VERIFY, json={"challenge_id": data["challenge_id"], "otp": code})
    assert code not in caplog.text
    assert code not in bad.text and code not in good.text


# ---------- races and cleanup ----------


# Two sign-ups for one email: the first verified wins, the other challenge is consumed (no second account).
def test_two_challenges_same_email(client, campus, fake_email, db_session, clock) -> None:
    email = f"{uuid.uuid4().hex[:8]}@example.com"
    first, first_code = start(client, campus, fake_email, email)
    second, second_code = start(client, campus, fake_email, email)
    assert client.post(VERIFY, json={"challenge_id": second["challenge_id"], "otp": second_code}).status_code == 201
    late = client.post(VERIFY, json={"challenge_id": first["challenge_id"], "otp": first_code})
    assert late.status_code == 410
    assert users_with(db_session, email) == 1


# Cleanup deletes only challenges past their lifetime and old events; fresh ones and users stay.
def test_cleanup_removes_only_expired(client, campus, fake_email, db_session, clock) -> None:
    old, _ = start(client, campus, fake_email)
    clock.advance(minutes=61)
    fresh, fresh_code = start(client, campus, fake_email)  # start runs the cleanup
    ids = set(db_session.scalars(select(PendingRegistration.challenge_id)))
    assert old["challenge_id"] not in ids and fresh["challenge_id"] in ids
    assert client.post(VERIFY, json={"challenge_id": old["challenge_id"], "otp": "000000"}).status_code == 410
    assert client.post(VERIFY, json={"challenge_id": fresh["challenge_id"], "otp": fresh_code}).status_code == 201
    service = RegistrationService(db_session, fake_email, "test")
    clock.advance(minutes=120)
    service.cleanup_expired(clock.now)
    assert users_with(db_session, fresh["email"]) == 1  # users are never touched
    assert db_session.scalar(select(func.count()).select_from(AuthRateEvent).where(
        AuthRateEvent.created_at < clock.now - timedelta(minutes=60))) == 0


# ---------- SMTP sender ----------


# A pretend SMTP server that records what the sender did.
class FakeSmtp:
    log: list[str] = []
    fail_on: str | None = None

    # Records the connection (no network).
    def __init__(self, host: str, port: int, timeout: float = 0, context=None) -> None:
        FakeSmtp.log.append(f"connect {host}:{port} tls_context={context is not None}")

    def __enter__(self) -> "FakeSmtp":
        return self

    def __exit__(self, *exc_info: object) -> None:
        FakeSmtp.log.append("quit")

    def ehlo(self) -> None:
        FakeSmtp.log.append("ehlo")

    def starttls(self, context=None) -> None:
        FakeSmtp.log.append(f"starttls verify={context.verify_mode.name}")
        if FakeSmtp.fail_on == "starttls":
            raise smtplib.SMTPNotSupportedError("STARTTLS extension not supported by server.")

    def login(self, username: str, password: str) -> None:
        FakeSmtp.log.append(f"login {username}")

    def send_message(self, message) -> dict:
        FakeSmtp.log.append(f"send to={message['To']}")
        return {}


# STARTTLS is always used (with certificate checks) before login, and a server without TLS is a failure.
def test_smtp_sender_uses_tls(monkeypatch: pytest.MonkeyPatch, caplog) -> None:
    FakeSmtp.log, FakeSmtp.fail_on = [], None
    monkeypatch.setattr(smtplib, "SMTP", FakeSmtp)
    sender = SmtpEmailSender("smtp.example.invalid", 587, "bites@example.com", "starttls", "user", "app-password")
    sender.send(OutgoingEmail(to="s@example.com", subject="Code", text="Your code is 123456."))
    assert FakeSmtp.log[:4] == ["connect smtp.example.invalid:587 tls_context=False", "ehlo", "starttls verify=CERT_REQUIRED", "ehlo"]
    assert FakeSmtp.log.index("login user") > FakeSmtp.log.index("starttls verify=CERT_REQUIRED")

    FakeSmtp.log, FakeSmtp.fail_on = [], "starttls"
    with caplog.at_level(logging.WARNING), pytest.raises(EmailDeliveryError) as failed:
        sender.send(OutgoingEmail(to="s@example.com", subject="Code", text="Your code is 654321."))
    assert not any(line.startswith("login") or line.startswith("send") for line in FakeSmtp.log)
    assert "654321" not in str(failed.value) and "654321" not in caplog.text and "app-password" not in caplog.text


# Implicit TLS ("ssl") connects with a verifying TLS context from the first byte.
def test_smtp_sender_implicit_tls(monkeypatch: pytest.MonkeyPatch) -> None:
    FakeSmtp.log, FakeSmtp.fail_on = [], None
    monkeypatch.setattr(smtplib, "SMTP_SSL", FakeSmtp)
    SmtpEmailSender("smtp.example.invalid", 465, "bites@example.com", "ssl").send(
        OutgoingEmail(to="s@example.com", subject="Code", text="x"))
    assert FakeSmtp.log[0] == "connect smtp.example.invalid:465 tls_context=True"


# Without SMTP_HOST / SMTP_FROM_EMAIL the app's sender refuses every send instead of pretending.
def test_factory_without_smtp(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(settings, "SMTP_HOST", None)
    sender = build_email_sender()
    assert sender.is_configured is False
    with pytest.raises(EmailDeliveryError):
        sender.send(OutgoingEmail(to="s@example.com", subject="x", text="x"))
