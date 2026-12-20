import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

import jwt
from pwdlib import PasswordHash
from pwdlib.hashers.argon2 import Argon2Hasher

from app.core.config import settings
from app.exceptions.auth_exceptions import InvalidTokenError

# Only HS256 is accepted; this stops "algorithm switching" attacks.
JWT_ALGORITHM = "HS256"
ACCESS_TOKEN_TYPE = "access"

_password_hasher = PasswordHash((Argon2Hasher(),))


# Turns a plain password into a salted Argon2 hash that is safe to store.
def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


# Checks a plain password against a stored Argon2 hash.
def verify_password(password: str, password_hash: str) -> bool:
    return _password_hasher.verify(password, password_hash)


# Creates a signed access token whose subject is the user's id.
def create_access_token(user_id: uuid.UUID) -> str:
    issued_at = datetime.now(timezone.utc)
    expires_at = issued_at + timedelta(minutes=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES)
    claims = {
        "sub": str(user_id),
        "iat": issued_at,
        "exp": expires_at,
        "iss": settings.JWT_ISSUER,
        "aud": settings.JWT_AUDIENCE,
        "type": ACCESS_TOKEN_TYPE,
    }
    return jwt.encode(claims, settings.JWT_SECRET, algorithm=JWT_ALGORITHM)


# Verifies a token (signature, algorithm, expiry, issuer, audience, type) and returns its claims.
def decode_access_token(token: str) -> dict[str, Any]:
    try:
        claims = jwt.decode(
            token,
            settings.JWT_SECRET,
            algorithms=[JWT_ALGORITHM],
            issuer=settings.JWT_ISSUER,
            audience=settings.JWT_AUDIENCE,
            options={"require": ["sub", "iat", "exp", "iss", "aud"]},
        )
    except jwt.PyJWTError as error:
        raise InvalidTokenError("Invalid or expired token") from error
    if claims.get("type") != ACCESS_TOKEN_TYPE:
        raise InvalidTokenError("Wrong token type")
    return claims
