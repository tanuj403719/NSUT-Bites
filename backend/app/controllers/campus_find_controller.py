import uuid
from collections.abc import Awaitable, Callable
from typing import TypeVar

from fastapi import HTTPException, status

from app.controllers.swiggy_order_controller import swiggy_error_to_http
from app.exceptions.campus_find_exceptions import (
    CampusFindError,
    CampusFindNotFoundError,
    CampusFindNotPublishedError,
    DuplicateCampusFindError,
    PurchaseNotVerifiableError,
    SelfVoteNotAllowedError,
    VerificationCooldownError,
    VerificationNotPossibleError,
)
from app.exceptions.swiggy_exceptions import SwiggyError
from app.repositories.campus_find_repository import FeedFilters
from app.schemas.campus_find_schema import (
    CampusFindActionResponse,
    CampusFindCreate,
    CampusFindFeedResponse,
    CampusFindMineResponse,
    CampusFindOwnerResponse,
    CampusFindResponse,
    CampusFindUpdate,
)
from app.services.campus_find_service import CampusFindService

T = TypeVar("T")


# Turns a Campus Finds error into a short, safe HTTP error with a reason code.
# Public so the helpful-vote controller can reuse the same mapping.
def campus_find_error_to_http(error: CampusFindError) -> HTTPException:
    detail = {"code": error.code, "message": error.message}
    if isinstance(error, CampusFindNotFoundError):
        return HTTPException(status.HTTP_404_NOT_FOUND, detail)
    if isinstance(error, SelfVoteNotAllowedError):
        return HTTPException(status.HTTP_403_FORBIDDEN, detail)
    if isinstance(error, (DuplicateCampusFindError, CampusFindNotPublishedError)):
        return HTTPException(status.HTTP_409_CONFLICT, detail)
    if isinstance(error, VerificationCooldownError):
        return HTTPException(
            status.HTTP_429_TOO_MANY_REQUESTS, detail, headers={"Retry-After": str(error.retry_after_seconds)}
        )
    if isinstance(error, VerificationNotPossibleError):
        return HTTPException(status.HTTP_409_CONFLICT, detail)
    if isinstance(error, PurchaseNotVerifiableError):
        return HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, detail)
    return HTTPException(status.HTTP_400_BAD_REQUEST, detail)


# Runs a service call and converts Campus Finds and Swiggy errors into HTTP errors.
async def _run(call: Callable[[], Awaitable[T]]) -> T:
    try:
        return await call()
    except CampusFindError as error:
        raise campus_find_error_to_http(error)
    except SwiggyError as error:
        raise swiggy_error_to_http(error)


# Same as _run, for service calls that do not talk to Swiggy.
def _run_sync(call: Callable[[], T]) -> T:
    try:
        return call()
    except CampusFindError as error:
        raise campus_find_error_to_http(error)


# Creates a Campus Find after verifying the selected purchase with Swiggy.
async def create(request: CampusFindCreate, service: CampusFindService) -> CampusFindActionResponse:
    return await _run(lambda: service.create(request))


# Re-runs Repeat-3 verification for the author's review.
async def verify(find_id: uuid.UUID, service: CampusFindService) -> CampusFindActionResponse:
    return await _run(lambda: service.verify(find_id))


# Returns one page of the student's campus feed.
def list_feed(filters: FeedFilters, service: CampusFindService) -> CampusFindFeedResponse:
    return _run_sync(lambda: service.list_feed(filters))


# Returns the student's own reviews.
def list_mine(status_filter: str | None, service: CampusFindService) -> CampusFindMineResponse:
    return _run_sync(lambda: service.list_mine(status_filter))


# Returns one review the student may see.
def get(find_id: uuid.UUID, service: CampusFindService) -> CampusFindResponse:
    return _run_sync(lambda: service.get(find_id))


# Edits the rating and/or review text of the author's review.
def update(find_id: uuid.UUID, changes: CampusFindUpdate, service: CampusFindService) -> CampusFindOwnerResponse:
    return _run_sync(lambda: service.update(find_id, changes))


# Deletes the author's review.
def delete(find_id: uuid.UUID, service: CampusFindService) -> None:
    _run_sync(lambda: service.delete(find_id))
