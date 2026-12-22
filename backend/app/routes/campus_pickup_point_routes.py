from fastapi import APIRouter, Depends, status

from app.controllers import campus_pickup_point_controller
from app.dependencies.auth import get_current_user
from app.dependencies.campus_drop import get_pickup_point_service
from app.schemas.campus_pickup_point_schema import PickupPointCreate, PickupPointListResponse, PickupPointResponse
from app.services.campus_pickup_point_service import CampusPickupPointService

# Every pickup point route needs the NSUT Bites login.
router = APIRouter(
    prefix="/api/v1/campus/pickup-points", tags=["campus-pickup-points"], dependencies=[Depends(get_current_user)]
)


# GET /api/v1/campus/pickup-points: the active pickup points of YOUR campus.
@router.get("", response_model=PickupPointListResponse)
def list_pickup_points(
    service: CampusPickupPointService = Depends(get_pickup_point_service),
) -> PickupPointListResponse:
    return campus_pickup_point_controller.list_active(service)


# POST /api/v1/campus/pickup-points: operators add a proposed pickup point to THEIR campus (201).
@router.post("", response_model=PickupPointResponse, status_code=status.HTTP_201_CREATED)
def create_pickup_point(
    request: PickupPointCreate, service: CampusPickupPointService = Depends(get_pickup_point_service)
) -> PickupPointResponse:
    return campus_pickup_point_controller.create(request, service)
