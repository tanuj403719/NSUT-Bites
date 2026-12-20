from fastapi import APIRouter, Depends

from app.controllers import swiggy_controller
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.swiggy_schema import (
    SwiggyConnectResponse,
    SwiggyDisconnectResponse,
    SwiggyStatusResponse,
)
from app.services.swiggy_service import SwiggyService

# Every route needs the NSUT Bites login. Swiggy's own login is a separate thing.
router = APIRouter(prefix="/api/v1/swiggy", tags=["swiggy"])


# Builds the service (a function, so tests can replace it).
def get_swiggy_service() -> SwiggyService:
    return SwiggyService()


# POST /api/v1/swiggy/connect: starts the Swiggy login and returns the official login link.
@router.post("/connect", response_model=SwiggyConnectResponse)
async def connect(
    current_user: User = Depends(get_current_user),
    service: SwiggyService = Depends(get_swiggy_service),
) -> SwiggyConnectResponse:
    return await swiggy_controller.connect(current_user.id, service)


# GET /api/v1/swiggy/status: shows only your own Swiggy connection state.
@router.get("/status", response_model=SwiggyStatusResponse)
async def status(
    current_user: User = Depends(get_current_user),
    service: SwiggyService = Depends(get_swiggy_service),
) -> SwiggyStatusResponse:
    return swiggy_controller.get_status(current_user.id, service)


# DELETE /api/v1/swiggy/connection: forgets your Swiggy login here (and optionally ends it at Swiggy).
@router.delete("/connection", response_model=SwiggyDisconnectResponse)
async def disconnect(
    revoke_at_swiggy: bool = False,
    current_user: User = Depends(get_current_user),
    service: SwiggyService = Depends(get_swiggy_service),
) -> SwiggyDisconnectResponse:
    return await swiggy_controller.disconnect(current_user.id, revoke_at_swiggy, service)
