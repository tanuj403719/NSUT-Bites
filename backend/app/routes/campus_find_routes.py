import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query, Response, status

from app.controllers import campus_find_controller, campus_find_vote_controller
from app.dependencies.auth import get_current_user
from app.dependencies.campus_find import get_campus_find_service, get_campus_find_vote_service
from app.repositories.campus_find_repository import FeedFilters
from app.schemas.campus_find_schema import (
    CampusFindActionResponse,
    CampusFindCreate,
    CampusFindFeedResponse,
    CampusFindMineResponse,
    CampusFindOwnerResponse,
    CampusFindResponse,
    CampusFindStatus,
    CampusFindUpdate,
    FeedSort,
)
from app.schemas.campus_find_vote_schema import HelpfulVoteResponse
from app.services.campus_find_service import CampusFindService
from app.services.campus_find_vote_service import CampusFindVoteService

# Every Campus Finds route needs the NSUT Bites login.
router = APIRouter(prefix="/api/v1/campus-finds", tags=["campus-finds"], dependencies=[Depends(get_current_user)])


# POST /api/v1/campus-finds: share a review of a dish from one of YOUR Swiggy orders (201, pending or published).
@router.post("", response_model=CampusFindActionResponse, status_code=status.HTTP_201_CREATED)
async def create_campus_find(
    request: CampusFindCreate, service: CampusFindService = Depends(get_campus_find_service)
) -> CampusFindActionResponse:
    return await campus_find_controller.create(request, service)


# GET /api/v1/campus-finds: published, repeat-verified posts from YOUR campus, with filters and paging.
@router.get("", response_model=CampusFindFeedResponse)
def list_campus_feed(
    max_price_paise: Annotated[int | None, Query(ge=0, description="Historical per-unit dish price limit")] = None,
    max_order_total_paise: Annotated[int | None, Query(ge=0, description="Historical whole-order total limit")] = None,
    min_rating: Annotated[int | None, Query(ge=1, le=5)] = None,
    query: Annotated[str | None, Query(min_length=1, max_length=100, description="Search dish or restaurant")] = None,
    sort: FeedSort = "latest",
    limit: Annotated[int, Query(ge=1, le=50)] = 20,
    offset: Annotated[int, Query(ge=0, le=10_000)] = 0,
    service: CampusFindService = Depends(get_campus_find_service),
) -> CampusFindFeedResponse:
    filters = FeedFilters(max_price_paise, max_order_total_paise, min_rating, query, sort, limit, offset)
    return campus_find_controller.list_feed(filters, service)


# GET /api/v1/campus-finds/me: YOUR reviews, pending and published (declared before "/{find_id}").
@router.get("/me", response_model=CampusFindMineResponse)
def list_my_campus_finds(
    status_filter: Annotated[CampusFindStatus | None, Query(alias="status")] = None,
    service: CampusFindService = Depends(get_campus_find_service),
) -> CampusFindMineResponse:
    return campus_find_controller.list_mine(status_filter, service)


# GET /api/v1/campus-finds/{id}: one review (your own, or a published one from your campus; otherwise 404).
@router.get("/{find_id}", response_model=CampusFindOwnerResponse | CampusFindResponse)
def get_campus_find(
    find_id: uuid.UUID, service: CampusFindService = Depends(get_campus_find_service)
) -> CampusFindResponse:
    return campus_find_controller.get(find_id, service)


# POST /api/v1/campus-finds/{id}/verify: check your Swiggy history again (author only, with a cooldown).
@router.post("/{find_id}/verify", response_model=CampusFindActionResponse)
async def verify_campus_find(
    find_id: uuid.UUID, service: CampusFindService = Depends(get_campus_find_service)
) -> CampusFindActionResponse:
    return await campus_find_controller.verify(find_id, service)


# PATCH /api/v1/campus-finds/{id}: change your rating and/or review text (nothing else can be changed).
@router.patch("/{find_id}", response_model=CampusFindOwnerResponse)
def update_campus_find(
    find_id: uuid.UUID, changes: CampusFindUpdate, service: CampusFindService = Depends(get_campus_find_service)
) -> CampusFindOwnerResponse:
    return campus_find_controller.update(find_id, changes, service)


# PUT /api/v1/campus-finds/{id}/helpful: mark a published review from your campus as helpful (no body).
# Safe to repeat: you always have at most one vote. Your own and pending reviews cannot be voted on.
@router.put("/{find_id}/helpful", response_model=HelpfulVoteResponse)
def mark_campus_find_helpful(
    find_id: uuid.UUID, service: CampusFindVoteService = Depends(get_campus_find_vote_service)
) -> HelpfulVoteResponse:
    return campus_find_vote_controller.mark_helpful(find_id, service)


# DELETE /api/v1/campus-finds/{id}/helpful: remove YOUR helpful vote (safe to repeat; returns 200 with the count).
@router.delete("/{find_id}/helpful", response_model=HelpfulVoteResponse)
def remove_campus_find_helpful(
    find_id: uuid.UUID, service: CampusFindVoteService = Depends(get_campus_find_vote_service)
) -> HelpfulVoteResponse:
    return campus_find_vote_controller.remove_helpful(find_id, service)


# DELETE /api/v1/campus-finds/{id}: delete your review and its stored purchase evidence (204).
@router.delete("/{find_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_campus_find(find_id: uuid.UUID, service: CampusFindService = Depends(get_campus_find_service)) -> Response:
    campus_find_controller.delete(find_id, service)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
