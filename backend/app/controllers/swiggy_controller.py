import uuid

from fastapi import HTTPException, status

from app.exceptions.swiggy_exceptions import (
    SwiggyAuthorizationError,
    SwiggyAuthRequiredError,
    SwiggyConnectionBusyError,
    SwiggyConnectNotAllowedError,
    SwiggyError,
    SwiggyTimeoutError,
    SwiggyUnavailableError,
)
from app.schemas.swiggy_schema import (
    SwiggyConnectResponse,
    SwiggyDisconnectResponse,
    SwiggyStatusResponse,
)
from app.services.swiggy_service import SwiggyService


# Starts the Swiggy login and turns connection problems into clear HTTP errors.
async def connect(user_id: uuid.UUID, service: SwiggyService) -> SwiggyConnectResponse:
    try:
        return await service.connect_account(user_id)
    except SwiggyConnectNotAllowedError:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Swiggy connections are only allowed in local development")
    except SwiggyConnectionBusyError:
        raise HTTPException(
            status.HTTP_409_CONFLICT,
            "Another Swiggy login is in progress. Finish or disconnect it, then try again.",
        )
    except (SwiggyAuthRequiredError, SwiggyAuthorizationError) as error:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, f"Swiggy did not accept the authorization request: {error}")
    except SwiggyTimeoutError:
        raise HTTPException(status.HTTP_504_GATEWAY_TIMEOUT, "Swiggy did not respond in time")
    except (SwiggyUnavailableError, SwiggyError):
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, "Swiggy is currently unavailable")


# Returns the logged-in student's own Swiggy connection status.
def get_status(user_id: uuid.UUID, service: SwiggyService) -> SwiggyStatusResponse:
    return service.get_connection_status(user_id)


# Disconnects the logged-in student's Swiggy account.
async def disconnect(
    user_id: uuid.UUID, revoke_provider_session: bool, service: SwiggyService
) -> SwiggyDisconnectResponse:
    return await service.disconnect_account(user_id, revoke_provider_session)
