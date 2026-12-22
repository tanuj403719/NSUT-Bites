from app.controllers.campus_drop_controller import run
from app.schemas.campus_pickup_point_schema import PickupPointCreate, PickupPointListResponse, PickupPointResponse
from app.services.campus_pickup_point_service import CampusPickupPointService


# Returns the active pickup points of the user's campus.
def list_active(service: CampusPickupPointService) -> PickupPointListResponse:
    return run(service.list_active)


# Creates a pickup point (operators only); errors become 403, 409 or 422.
def create(request: PickupPointCreate, service: CampusPickupPointService) -> PickupPointResponse:
    return run(lambda: service.create(request))
