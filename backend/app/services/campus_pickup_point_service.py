"""Campus pickup points: where students collect a Campus Drop. Operators create them; students list them."""

from decimal import Decimal

from sqlalchemy.exc import IntegrityError

from app.exceptions.campus_drop_exceptions import DuplicatePickupPointError
from app.models.campus_pickup_point import CampusPickupPoint
from app.repositories.campus_pickup_point_repository import CampusPickupPointRepository
from app.schemas.campus_pickup_point_schema import PickupPointCreate, PickupPointListResponse, PickupPointResponse
from app.services.campus_actor import CampusActor, require_operator
from app.utils.text import normalize_name

SIX_DECIMALS = Decimal("0.000001")


# Turns a coordinate into an exact decimal with 6 places (the stored precision).
def _coordinate(value: float) -> Decimal:
    return Decimal(str(value)).quantize(SIX_DECIMALS)


# Builds the API answer for one pickup point.
def to_pickup_point_response(point: CampusPickupPoint) -> PickupPointResponse:
    return PickupPointResponse(
        id=point.id, name=point.name, description=point.description, latitude=float(point.latitude),
        longitude=float(point.longitude), is_active=point.is_active, created_at=point.created_at,
    )


# Business rules for pickup points, for one logged-in user.
class CampusPickupPointService:
    # Needs the repository and who is asking (user, campus and role come from the login).
    def __init__(self, repository: CampusPickupPointRepository, actor: CampusActor) -> None:
        self._repository = repository
        self._actor = actor

    # Returns the active pickup points of the user's own campus.
    def list_active(self) -> PickupPointListResponse:
        points = self._repository.list_active(self._actor.campus_id)
        return PickupPointListResponse(items=[to_pickup_point_response(p) for p in points], count=len(points))

    # Lets an operator add a proposed pickup point to THEIR campus. Duplicate names are refused.
    def create(self, request: PickupPointCreate) -> PickupPointResponse:
        require_operator(self._actor)
        normalized = normalize_name(request.name)
        if self._repository.name_exists(self._actor.campus_id, normalized):
            raise DuplicatePickupPointError()
        point = CampusPickupPoint(
            campus_id=self._actor.campus_id, name=request.name, normalized_name=normalized,
            description=request.description, latitude=_coordinate(request.latitude),
            longitude=_coordinate(request.longitude), is_active=True,
        )
        try:
            self._repository.add(point)
            self._repository.commit()
        except IntegrityError as error:
            self._repository.rollback()
            if "uq_campus_pickup_points_campus_name" in str(error.orig):
                raise DuplicatePickupPointError() from None  # a simultaneous request with the same name won
            raise
        return to_pickup_point_response(point)
