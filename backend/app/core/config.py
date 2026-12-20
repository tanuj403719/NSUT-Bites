from pathlib import Path
from typing import Literal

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

    model_config = SettingsConfigDict(
        env_file=Path(__file__).resolve().parents[2] / ".env",
        extra="ignore",
    )


settings = Settings()
