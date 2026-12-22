from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


# Holds all app settings, read from environment variables or backend/.env.
class Settings(BaseSettings):
    APP_NAME: str = "NSUT Bites"
    ENVIRONMENT: str = "development"
    DATABASE_URL: str

    # JWT settings. The secret has no default on purpose: it must come from .env.
    JWT_SECRET: str
    JWT_ACCESS_TOKEN_EXPIRE_MINUTES: int = 30
    JWT_ISSUER: str = "nsut-bites"
    JWT_AUDIENCE: str = "nsut-bites-api"

    # Swiggy Food MCP settings. SWIGGY_MCP_MODE has no default on purpose:
    # you must choose "live" or "mock" yourself. The app never switches between them.
    SWIGGY_MCP_URL: str = "https://mcp.swiggy.com/food"
    SWIGGY_MCP_MODE: Literal["live", "mock"]
    SWIGGY_MCP_TIMEOUT_SECONDS: float = 15.0
    # Local-development OAuth: the callback address registered with Swiggy, and how long
    # an in-memory Swiggy connection may live. Restarting the backend always needs a reconnect.
    SWIGGY_OAUTH_CALLBACK_PORT: int = 8765
    SWIGGY_SESSION_LIFETIME_MINUTES: int = 120
    # Performance (Task 09A). Reuse ONE open MCP session per connected student instead of opening a new
    # one (plus a tool list) for every request. False restores the old one-session-per-request behaviour.
    SWIGGY_REUSE_MCP_SESSIONS: bool = True
    # A reused session that sits unused this long is closed (by its own owner task); the next request reopens.
    SWIGGY_MCP_SESSION_IDLE_SECONDS: float = Field(default=300.0, gt=0)
    # How long ONLY the chosen Swiggy address id may be reused for menus and order history. 0 turns it off.
    SWIGGY_ADDRESS_CACHE_SECONDS: float = Field(default=300.0, ge=0)
    # When True, Swiggy step timings (milliseconds and step names only, never data) are logged and kept in memory.
    SWIGGY_TIMING_LOGS: bool = False
    # Rate limits (Task 09B). After Swiggy answers 429 (or the MCP equivalent), NSUT Bites stops calling Swiggy
    # for a while. Swiggy's Retry-After is used when sent, otherwise the default; the wait is always kept between
    # SWIGGY_RATE_LIMIT_MIN_COOLDOWN_SECONDS and the max. These are OUR waits, not Swiggy quotas (none are published).
    SWIGGY_RATE_LIMIT_DEFAULT_COOLDOWN_SECONDS: int = Field(default=120, ge=1, le=3600)
    SWIGGY_RATE_LIMIT_MIN_COOLDOWN_SECONDS: int = Field(default=15, ge=1, le=3600)
    SWIGGY_RATE_LIMIT_MAX_COOLDOWN_SECONDS: int = Field(default=1800, ge=1, le=3600)

    # Campus Finds. The fingerprint secret has no default on purpose: it must come from .env.
    # It is used to make HMAC fingerprints of purchases, so raw Swiggy order ids are never stored.
    PURCHASE_FINGERPRINT_SECRET: str = Field(min_length=32)
    # Minimum wait between two manual re-verification requests for the same review.
    CAMPUS_FIND_VERIFY_COOLDOWN_SECONDS: int = Field(default=60, ge=0)
    # Upper limit on how many order-details calls one verification may make (Swiggy history holds at most 15).
    CAMPUS_FIND_MAX_DETAIL_LOOKUPS: int = Field(default=15, ge=1, le=15)

    # Campus Drops. The largest capacity an operator may set for one pickup slot in this prototype.
    # The database also has a hard ceiling of 100 (ck_campus_drops_capacity_ceiling), so this cannot go higher.
    CAMPUS_DROP_MAX_CAPACITY: int = Field(default=50, ge=1, le=100)
    # Hypothetical consolidated delivery cost for one Campus Drop, in paise (6000 = Rs 60), used when an operator
    # does not give one. It is a SIMULATION assumption only: not a Swiggy quote or an actual delivery charge.
    CAMPUS_DROP_DEFAULT_DELIVERY_FEE_PAISE: int = Field(default=6000, ge=0, le=100_000)

    # Email verification for new accounts (Task 09B). Without EMAIL_OTP_SECRET and SMTP settings the app still
    # starts and existing accounts can log in, but new registrations are refused (503) instead of faked.
    # Secret for keyed HMAC digests of one-time codes (codes are never stored in plain text). At least 32 chars.
    EMAIL_OTP_SECRET: SecretStr | None = Field(default=None, min_length=32)
    OTP_EXPIRY_MINUTES: int = Field(default=10, ge=1, le=60)
    # Wrong codes allowed per sign-up attempt before it is locked (a resend never resets this).
    OTP_MAX_ATTEMPTS: int = Field(default=5, ge=1, le=20)
    OTP_RESEND_COOLDOWN_SECONDS: int = Field(default=60, ge=10, le=3600)
    # Codes one sign-up attempt may send in total (the first one plus resends).
    OTP_MAX_SENDS_PER_CHALLENGE: int = Field(default=5, ge=1, le=20)
    # A sign-up attempt is deleted this long after it started, used or not (cleanup of expired challenges).
    OTP_CHALLENGE_LIFETIME_MINUTES: int = Field(default=60, ge=5, le=24 * 60)
    # Abuse limits over a sliding window, kept in the database so restarts and concurrency cannot reset them.
    OTP_RATE_WINDOW_MINUTES: int = Field(default=60, ge=1, le=24 * 60)
    OTP_SENDS_PER_EMAIL_PER_WINDOW: int = Field(default=5, ge=1)
    OTP_SENDS_PER_IP_PER_WINDOW: int = Field(default=20, ge=1)
    OTP_FAILED_VERIFIES_PER_EMAIL_PER_WINDOW: int = Field(default=10, ge=1)
    OTP_FAILED_VERIFIES_PER_IP_PER_WINDOW: int = Field(default=30, ge=1)
    # Legacy accounts made before email verification existed are NOT marked verified. False keeps them able to
    # log in (their profile shows "not verified"); True refuses login until the email is verified.
    REQUIRE_VERIFIED_EMAIL_FOR_LOGIN: bool = False

    # Outgoing email (SMTP). Never hardcode these: they come from backend/.env only.
    SMTP_HOST: str | None = None
    SMTP_PORT: int = Field(default=587, ge=1, le=65535)
    SMTP_USERNAME: str | None = None
    SMTP_PASSWORD: SecretStr | None = None
    SMTP_FROM_EMAIL: str | None = None
    # "starttls" (usually port 587) or "ssl" (implicit TLS, usually port 465). Plain-text SMTP is not offered.
    SMTP_SECURITY: Literal["starttls", "ssl"] = "starttls"
    SMTP_TIMEOUT_SECONDS: float = Field(default=15.0, gt=0, le=120)

    # Treats an empty value in .env (for example "SMTP_HOST=") as "not set", so the app still starts.
    @field_validator("EMAIL_OTP_SECRET", "SMTP_HOST", "SMTP_USERNAME", "SMTP_PASSWORD", "SMTP_FROM_EMAIL", mode="before")
    @classmethod
    def empty_means_unset(cls, value: object) -> object:
        if isinstance(value, str) and not value.strip():
            return None
        return value

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
    )


settings = Settings()
