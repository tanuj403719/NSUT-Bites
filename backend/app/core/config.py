from pathlib import Path
from typing import Literal

from pydantic import Field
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

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
    )


settings = Settings()
