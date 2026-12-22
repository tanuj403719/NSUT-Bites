from typing import Literal

from pydantic import BaseModel

ConnectionStatusName = Literal["disconnected", "pending", "connected", "failed", "expired"]


# Answer to "connect my Swiggy account". The URL is shown only to the student who asked for it.
class SwiggyConnectResponse(BaseModel):
    status: ConnectionStatusName
    authorization_url: str | None = None  # open this in your browser to log in on Swiggy
    expires_in: int | None = None  # seconds left to finish the browser login


# Answer to "what is my Swiggy connection state?". It never contains tokens or codes.
class SwiggyStatusResponse(BaseModel):
    status: ConnectionStatusName
    connected: bool
    message: str
    # Seconds left in NSUT Bites' own pause after Swiggy rate-limited us (None = no pause). While it runs,
    # food requests and reconnects are refused locally. It is our wait, not a guaranteed Swiggy reset time.
    cooldown_seconds: int | None = None


# Answer to "disconnect my Swiggy account".
class SwiggyDisconnectResponse(BaseModel):
    status: ConnectionStatusName
    message: str
    provider_session_revoked: bool  # True only if Swiggy was also asked to end the session
