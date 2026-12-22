import uuid

from app.controllers.campus_find_controller import campus_find_error_to_http
from app.exceptions.campus_find_exceptions import CampusFindError
from app.schemas.campus_find_vote_schema import HelpfulVoteResponse
from app.services.campus_find_vote_service import CampusFindVoteService


# Marks a review as helpful; turns rule violations into HTTP errors (404, 403 own review, 409 pending).
def mark_helpful(find_id: uuid.UUID, service: CampusFindVoteService) -> HelpfulVoteResponse:
    try:
        return service.mark_helpful(find_id)
    except CampusFindError as error:
        raise campus_find_error_to_http(error)


# Removes the student's own helpful vote; a review the student cannot see gives 404.
def remove_helpful(find_id: uuid.UUID, service: CampusFindVoteService) -> HelpfulVoteResponse:
    try:
        return service.remove_helpful(find_id)
    except CampusFindError as error:
        raise campus_find_error_to_http(error)
