import uuid
from collections.abc import Callable
from typing import TypeVar

from fastapi import HTTPException, status

from app.exceptions.campus_drop_exceptions import (
    BookingClosedError,
    CampusDropError,
    CampusDropFullError,
    CampusDropNotFoundError,
    CutoffNotReachedError,
    DuplicateCampusDropError,
    DuplicatePickupPointError,
    EmptyBasketError,
    InvalidDropScheduleError,
    InvalidDropTransitionError,
    MenuItemNotInDropError,
    MenuItemUnavailableError,
    NotJoinedError,
    OperatorRequiredError,
    PickupPointInactiveError,
    PickupPointNotFoundError,
    PickupWindowExpiredError,
)
from app.repositories.campus_drop_repository import DropFilters
from app.schemas.campus_drop_schema import (
    CampusDropActionResponse,
    CampusDropCancel,
    CampusDropCreate,
    CampusDropListResponse,
    CampusDropMineResponse,
    CampusDropResponse,
)
from app.services.campus_drop_service import CampusDropService

T = TypeVar("T")

# Which HTTP status each Campus Drop error becomes.
_STATUS_BY_ERROR: list[tuple[type[CampusDropError], int]] = [
    (OperatorRequiredError, status.HTTP_403_FORBIDDEN),
    (CampusDropNotFoundError, status.HTTP_404_NOT_FOUND),
    (PickupPointNotFoundError, status.HTTP_404_NOT_FOUND),
    (InvalidDropScheduleError, status.HTTP_422_UNPROCESSABLE_CONTENT),
    (PickupPointInactiveError, status.HTTP_409_CONFLICT),
    (DuplicatePickupPointError, status.HTTP_409_CONFLICT),
    (DuplicateCampusDropError, status.HTTP_409_CONFLICT),
    (BookingClosedError, status.HTTP_409_CONFLICT),
    (CampusDropFullError, status.HTTP_409_CONFLICT),
    (CutoffNotReachedError, status.HTTP_409_CONFLICT),
    (PickupWindowExpiredError, status.HTTP_409_CONFLICT),
    (InvalidDropTransitionError, status.HTTP_409_CONFLICT),
    (MenuItemNotInDropError, status.HTTP_422_UNPROCESSABLE_CONTENT),
    (NotJoinedError, status.HTTP_409_CONFLICT),
    (MenuItemUnavailableError, status.HTTP_409_CONFLICT),
    (EmptyBasketError, status.HTTP_409_CONFLICT),
]


# Turns a pickup point / Campus Drop error into a short, safe HTTP error with a reason code.
# Public so the pickup point controller can reuse the same mapping.
def campus_drop_error_to_http(error: CampusDropError) -> HTTPException:
    detail = {"code": error.code, "message": error.message}
    for error_type, http_status in _STATUS_BY_ERROR:
        if isinstance(error, error_type):
            return HTTPException(http_status, detail)
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail)


# Runs a service call and converts Campus Drop errors into HTTP errors.
def run(call: Callable[[], T]) -> T:
    try:
        return call()
    except CampusDropError as error:
        raise campus_drop_error_to_http(error)


# Returns one page of the campus's drops.
def list_drops(filters: DropFilters, service: CampusDropService) -> CampusDropListResponse:
    return run(lambda: service.list_drops(filters))


# Returns the drops the student has joined.
def list_mine(service: CampusDropService) -> CampusDropMineResponse:
    return run(service.list_mine)


# Returns one drop of the student's campus.
def get(drop_id: uuid.UUID, service: CampusDropService) -> CampusDropResponse:
    return run(lambda: service.get(drop_id))


# Creates a drop (operators only).
def create(request: CampusDropCreate, service: CampusDropService) -> CampusDropActionResponse:
    return run(lambda: service.create(request))


# Joins a drop for the logged-in student.
def join(drop_id: uuid.UUID, service: CampusDropService) -> CampusDropActionResponse:
    return run(lambda: service.join(drop_id))


# Leaves a drop for the logged-in student.
def leave(drop_id: uuid.UUID, service: CampusDropService) -> CampusDropActionResponse:
    return run(lambda: service.leave(drop_id))


# Finalizes a drop after its cutoff (operators only).
def finalize(drop_id: uuid.UUID, service: CampusDropService) -> CampusDropActionResponse:
    return run(lambda: service.finalize(drop_id))


# Cancels a drop for an operational reason (operators only).
def cancel(drop_id: uuid.UUID, request: CampusDropCancel, service: CampusDropService) -> CampusDropActionResponse:
    return run(lambda: service.cancel(drop_id, request))
