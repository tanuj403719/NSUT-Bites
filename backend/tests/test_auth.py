import re
import uuid
from datetime import datetime, timedelta, timezone

import jwt
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token
from app.models import Campus, User
from conftest import register_verified

PASSWORD = "correct-horse-battery-staple"


# Builds a valid registration body; overrides change single fields.
def register_body(campus: Campus, **overrides) -> dict:
    body = {
        "full_name": "Test Student",
        "email": f"{uuid.uuid4().hex[:8]}@example.com",
        "password": PASSWORD,
        "campus_slug": campus.slug,
    }
    body.update(overrides)
    return body


# Registers a verified student through start -> emailed code -> verify, and returns the user's public data.
def register_ok(client: TestClient, campus: Campus, **overrides) -> dict:
    body = register_body(campus, **overrides)
    return register_verified(client, campus, email=body["email"], password=body["password"],
                             full_name=body["full_name"])["user"]


# Logs in and returns the access token string.
def login_token(client: TestClient, email: str, password: str = PASSWORD) -> str:
    response = client.post("/api/v1/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200, response.text
    return response.json()["access_token"]


# Builds an Authorization header for a token.
def bearer(token: str) -> dict:
    return {"Authorization": f"Bearer {token}"}


# ---------- Registration ----------


# A verified sign-up gives role student, a VERIFIED email and an UNVERIFIED campus.
def test_register_success(client: TestClient, campus: Campus) -> None:
    data = register_ok(client, campus)
    assert data["role"] == "student"
    assert data["is_email_verified"] is True
    assert data["is_campus_verified"] is False
    assert data["is_active"] is True
    assert data["campus_id"] == str(campus.id)


# The stored password is an Argon2 hash and the response never contains it.
def test_password_hashed_and_hidden(
    client: TestClient, campus: Campus, db_session: Session
) -> None:
    data = register_ok(client, campus)
    assert "password" not in data and "password_hash" not in data
    stored = db_session.scalar(select(User).where(User.id == uuid.UUID(data["id"])))
    assert stored.password_hash.startswith("$argon2")
    assert PASSWORD not in stored.password_hash


# The old one-step endpoint is retired: it answers 410 and never creates a user.
def test_old_register_endpoint_cannot_bypass_verification(client: TestClient, campus: Campus, db_session: Session) -> None:
    body = register_body(campus, email="bypass@example.com")
    response = client.post("/api/v1/auth/register", json=body)
    assert response.status_code == 410
    assert response.json()["detail"]["code"] == "EMAIL_VERIFICATION_REQUIRED"
    assert db_session.scalar(select(User).where(User.email == "bypass@example.com")) is None
    assert client.post("/api/v1/auth/login", json={"email": body["email"], "password": PASSWORD}).status_code == 401


# Starting again with a registered email (any letter case) looks the same as a new email (no enumeration),
# but that inbox gets an "already has an account" note instead of a code, so no second account can appear.
def test_duplicate_email_gets_note_not_code(client: TestClient, campus: Campus, fake_email) -> None:
    register_ok(client, campus, email="mixed@example.com")
    again = client.post("/api/v1/auth/register/start", json=register_body(campus, email="Mixed@Example.com"))
    assert again.status_code == 202
    assert set(again.json()) == {"challenge_id", "email", "expires_in", "resend_available_in", "resends_left"}
    note = fake_email.sent[-1]
    assert note.to == "mixed@example.com" and "already exists" in note.text
    assert not re.search(r"\b\d{6}\b", note.text)


# An unknown campus slug gives 404.
def test_unknown_campus_404(client: TestClient, campus: Campus) -> None:
    response = client.post(
        "/api/v1/auth/register/start", json=register_body(campus, campus_slug="no-such-campus")
    )
    assert response.status_code == 404


# An inactive campus is rejected with 400.
def test_inactive_campus_400(client: TestClient, campus: Campus, db_session: Session) -> None:
    campus.is_active = False
    db_session.flush()
    response = client.post("/api/v1/auth/register/start", json=register_body(campus))
    assert response.status_code == 400


# Bad email or too-short password gives 422.
@pytest.mark.parametrize(
    "overrides",
    [
        {"email": "not-an-email"},
        {"password": "short"},
        {"password": "x" * 129},
        {"full_name": "   "},
        {"campus_slug": ""},
    ],
)
def test_invalid_fields_422(client: TestClient, campus: Campus, overrides: dict) -> None:
    response = client.post("/api/v1/auth/register/start", json=register_body(campus, **overrides))
    assert response.status_code == 422


# Extra fields like role or verification flags are refused, so nobody can self-promote or self-verify.
@pytest.mark.parametrize(
    "extra", [{"role": "admin"}, {"is_email_verified": True}, {"is_campus_verified": True}]
)
def test_cannot_set_privileged_fields(client: TestClient, campus: Campus, extra: dict) -> None:
    response = client.post("/api/v1/auth/register/start", json=register_body(campus, **extra))
    assert response.status_code == 422


# Passwords are not trimmed: a password with spaces must be typed exactly.
def test_password_not_trimmed(client: TestClient, campus: Campus) -> None:
    spaced = "  " + PASSWORD + "  "
    data = register_ok(client, campus, password=spaced)
    assert client.post(
        "/api/v1/auth/login", json={"email": data["email"], "password": PASSWORD}
    ).status_code == 401
    assert login_token(client, data["email"], spaced)


# Legacy accounts (created before email verification) are not marked verified. They can still log in by
# default; with REQUIRE_VERIFIED_EMAIL_FOR_LOGIN they get 403 EMAIL_NOT_VERIFIED (only after a correct password).
def test_legacy_unverified_account_login(client: TestClient, campus: Campus, db_session: Session,
                                         monkeypatch: pytest.MonkeyPatch) -> None:
    from app.core.security import hash_password

    legacy = User(campus_id=campus.id, full_name="Legacy", email="legacy@example.com",
                  password_hash=hash_password(PASSWORD), role="student", is_email_verified=False)
    db_session.add(legacy)
    db_session.flush()
    assert login_token(client, "legacy@example.com")
    monkeypatch.setattr(settings, "REQUIRE_VERIFIED_EMAIL_FOR_LOGIN", True)
    refused = client.post("/api/v1/auth/login", json={"email": "legacy@example.com", "password": PASSWORD})
    assert refused.status_code == 403 and refused.json()["detail"]["code"] == "EMAIL_NOT_VERIFIED"
    wrong = client.post("/api/v1/auth/login", json={"email": "legacy@example.com", "password": "wrong-password-123"})
    assert wrong.status_code == 401  # a wrong password never learns the verification state
    db_session.refresh(legacy)
    assert legacy.is_email_verified is False


# ---------- Login ----------


# Correct credentials return a bearer token (email case does not matter).
def test_login_success(client: TestClient, campus: Campus) -> None:
    data = register_ok(client, campus, email="login@example.com")
    response = client.post(
        "/api/v1/auth/login", json={"email": "LOGIN@example.com", "password": PASSWORD}
    )
    assert response.status_code == 200
    body = response.json()
    assert body["token_type"] == "bearer"
    assert body["expires_in"] == settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60
    claims = jwt.decode(
        body["access_token"],
        settings.JWT_SECRET,
        algorithms=["HS256"],
        audience=settings.JWT_AUDIENCE,
        issuer=settings.JWT_ISSUER,
    )
    assert claims["sub"] == data["id"] and claims["type"] == "access"


# A wrong password gives 401.
def test_login_wrong_password(client: TestClient, campus: Campus) -> None:
    data = register_ok(client, campus)
    response = client.post(
        "/api/v1/auth/login", json={"email": data["email"], "password": "wrong-password-123"}
    )
    assert response.status_code == 401


# An unknown email gives the same 401.
def test_login_unknown_user(client: TestClient) -> None:
    response = client.post(
        "/api/v1/auth/login", json={"email": "ghost@example.com", "password": PASSWORD}
    )
    assert response.status_code == 401


# An inactive account cannot log in, even with the right password.
def test_login_inactive_user(client: TestClient, campus: Campus, db_session: Session) -> None:
    data = register_ok(client, campus)
    user = db_session.get(User, uuid.UUID(data["id"]))
    user.is_active = False
    db_session.flush()
    response = client.post(
        "/api/v1/auth/login", json={"email": data["email"], "password": PASSWORD}
    )
    assert response.status_code == 401


# ---------- Protected endpoint ----------


# A valid token returns the user's own profile.
def test_me_with_valid_token(client: TestClient, campus: Campus) -> None:
    data = register_ok(client, campus)
    token = login_token(client, data["email"])
    response = client.get("/api/v1/users/me", headers=bearer(token))
    assert response.status_code == 200
    assert response.json()["id"] == data["id"]
    assert "password_hash" not in response.json()


# No token gives 401 with a Bearer challenge header.
def test_me_missing_token(client: TestClient) -> None:
    response = client.get("/api/v1/users/me")
    assert response.status_code == 401
    assert response.headers["www-authenticate"] == "Bearer"


# A garbage token gives 401.
def test_me_malformed_token(client: TestClient) -> None:
    assert client.get("/api/v1/users/me", headers=bearer("not.a.jwt")).status_code == 401


# Builds a token with custom claims, for testing bad tokens.
def forge_token(secret: str, user_id: uuid.UUID, **claim_overrides) -> str:
    now = datetime.now(timezone.utc)
    claims = {
        "sub": str(user_id),
        "iat": now,
        "exp": now + timedelta(minutes=5),
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "type": "access",
    }
    claims.update(claim_overrides)
    return jwt.encode(claims, secret, algorithm="HS256")


# An expired token gives 401.
def test_me_expired_token(client: TestClient, campus: Campus) -> None:
    data = register_ok(client, campus)
    past = datetime.now(timezone.utc) - timedelta(minutes=10)
    token = forge_token(
        settings.JWT_SECRET, uuid.UUID(data["id"]), iat=past - timedelta(minutes=5), exp=past
    )
    assert client.get("/api/v1/users/me", headers=bearer(token)).status_code == 401


# A token signed with the wrong secret gives 401.
def test_me_wrong_signature(client: TestClient, campus: Campus) -> None:
    data = register_ok(client, campus)
    token = forge_token("some-other-secret-that-is-long-enough-1234", uuid.UUID(data["id"]))
    assert client.get("/api/v1/users/me", headers=bearer(token)).status_code == 401


# A refresh-type / wrong audience token is not accepted as an access token.
@pytest.mark.parametrize("claim", [{"type": "refresh"}, {"aud": "someone-else"}])
def test_me_wrong_claims(client: TestClient, campus: Campus, claim: dict) -> None:
    data = register_ok(client, campus)
    token = forge_token(settings.JWT_SECRET, uuid.UUID(data["id"]), **claim)
    assert client.get("/api/v1/users/me", headers=bearer(token)).status_code == 401


# A valid token for a user who does not exist gives 401.
def test_me_nonexistent_user(client: TestClient) -> None:
    token = create_access_token(uuid.uuid4())
    assert client.get("/api/v1/users/me", headers=bearer(token)).status_code == 401


# A valid token stops working once the account is deactivated.
def test_me_inactive_user(client: TestClient, campus: Campus, db_session: Session) -> None:
    data = register_ok(client, campus)
    token = login_token(client, data["email"])
    db_session.get(User, uuid.UUID(data["id"])).is_active = False
    db_session.flush()
    assert client.get("/api/v1/users/me", headers=bearer(token)).status_code == 401


# ---------- Existing endpoints ----------


# Root and health endpoints still work.
def test_root_and_health(client: TestClient) -> None:
    assert client.get("/").status_code == 200
    health = client.get("/health")
    assert health.status_code == 200 and health.json()["database"] == "connected"
