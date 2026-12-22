import math

from fastapi import HTTPException, status

from app.exceptions.swiggy_exceptions import SwiggyRateLimitError
from app.integrations.swiggy.connection_manager import bounded_cooldown_seconds

RATE_LIMIT_CODE = "SWIGGY_RATE_LIMITED"


# Turns a seconds count into short words such as "about 2 minutes" or "about 40 seconds".
def _wait_in_words(seconds: int) -> str:
    if seconds >= 90:
        return f"about {math.ceil(seconds / 60)} minutes"
    return f"about {seconds} seconds"


# Builds the 429 answer for a Swiggy rate limit, shared by every Swiggy-backed API.
# It carries a reason code, the remaining wait and a Retry-After header. The wait is NSUT Bites' own
# pause before it asks Swiggy again; Swiggy publishes no quota or guaranteed reset time, so none is promised.
# The connection manager has already put the cooldown it applied (or the time left) on the error.
def swiggy_rate_limit_to_http(error: SwiggyRateLimitError) -> HTTPException:
    seconds = error.retry_after_seconds
    wait = max(1, math.ceil(seconds if seconds is not None else bounded_cooldown_seconds(None)))
    return HTTPException(
        status.HTTP_429_TOO_MANY_REQUESTS,
        {
            "code": RATE_LIMIT_CODE,
            "message": f"Swiggy is limiting requests right now. NSUT Bites will wait {_wait_in_words(wait)} "
            "before asking Swiggy again. Swiggy doesn't say exactly when its limit resets.",
            "retry_after_seconds": wait,
        },
        headers={"Retry-After": str(wait)},
    )
