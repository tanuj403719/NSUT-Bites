"""Email one-time codes (OTPs): creation, keyed digests and safe comparison.

Codes are never stored, logged or returned. Only a keyed HMAC-SHA256 digest is stored, and that digest is
bound to ONE sign-up challenge and ONE email address, so a code cannot be reused for another challenge or email.
"""

import hashlib
import hmac
import secrets

OTP_LENGTH = 6


# Makes a six-digit code with Python's cryptographic random generator (leading zeros allowed).
def generate_otp() -> str:
    return f"{secrets.randbelow(10 ** OTP_LENGTH):0{OTP_LENGTH}d}"


# Makes an opaque, unguessable id for a sign-up challenge (43 URL-safe characters, 256 random bits).
def new_challenge_id() -> str:
    return secrets.token_urlsafe(32)


# Keyed digest of a code, bound to its challenge and email: HMAC-SHA256(secret, "otp|challenge|email|code").
def digest_otp(secret: str, challenge_id: str, email: str, otp: str) -> str:
    message = f"otp|{challenge_id}|{email}|{otp}".encode()
    return hmac.new(secret.encode(), message, hashlib.sha256).hexdigest()


# Checks a typed code against the stored digest in constant time (no timing hints about how close it was).
def otp_matches(secret: str, challenge_id: str, email: str, otp: str, stored_digest: str) -> bool:
    return hmac.compare_digest(digest_otp(secret, challenge_id, email, otp), stored_digest)


# Keyed digest used to count actions per email or per client IP without storing the raw value.
def rate_key_digest(secret: str, kind: str, value: str) -> str:
    return hmac.new(secret.encode(), f"rate|{kind}|{value}".encode(), hashlib.sha256).hexdigest()
