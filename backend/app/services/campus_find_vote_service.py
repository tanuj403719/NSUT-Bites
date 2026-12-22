"""Helpful votes on Campus Finds.

A student may mark a published, repeat-verified review from their own campus as helpful, once.
Votes live only inside NSUT Bites: no Swiggy call is made, and nothing changes Swiggy ratings or rankings.
No reward of any kind is attached to a vote.
"""

import uuid

from sqlalchemy.exc import IntegrityError

from app.exceptions.campus_find_exceptions import (
    CampusFindNotFoundError,
    CampusFindNotPublishedError,
    SelfVoteNotAllowedError,
)
from app.models.campus_find import CampusFind
from app.repositories.campus_find_repository import CampusFindRepository
from app.repositories.campus_find_vote_repository import CampusFindVoteRepository, VoteSummary
from app.schemas.campus_find_vote_schema import HelpfulVoteResponse


# True if a review can receive helpful votes: it must be published AND repeat-verified.
def can_receive_votes(campus_find: CampusFind) -> bool:
    return campus_find.status == "published" and campus_find.repeat_purchase_verified


# Turns vote numbers into the API answer.
def _to_response(summary: VoteSummary) -> HelpfulVoteResponse:
    return HelpfulVoteResponse(helpful_count=summary.helpful_count, is_helpful_by_me=summary.is_helpful_by_me)


# Business rules for helpful votes, for one logged-in student.
class CampusFindVoteService:
    # Needs the two repositories and who is asking (user id and campus come from the login, never the request).
    def __init__(
        self,
        find_repository: CampusFindRepository,
        vote_repository: CampusFindVoteRepository,
        user_id: uuid.UUID,
        campus_id: uuid.UUID,
    ) -> None:
        self._finds = find_repository
        self._votes = vote_repository
        self._user_id = user_id
        self._campus_id = campus_id

    # Marks a review as helpful for this student. Calling it again changes nothing (still one vote).
    # Reviews the student cannot see (another campus, someone else's pending review) give "not found".
    def mark_helpful(self, find_id: uuid.UUID) -> HelpfulVoteResponse:
        campus_find = self._finds.get_visible(find_id, self._user_id, self._campus_id)
        if campus_find is None:
            raise CampusFindNotFoundError()
        if not can_receive_votes(campus_find):
            raise CampusFindNotPublishedError()
        if campus_find.user_id == self._user_id:
            raise SelfVoteNotAllowedError()
        try:
            # The insert repeats the checks itself and ignores a vote that already exists,
            # so a second (or simultaneous) request cannot create a duplicate.
            self._votes.add_if_eligible(find_id, self._user_id, self._campus_id)
            summary = self._votes.summary(find_id, self._user_id)
        except IntegrityError:
            # The review was deleted at the same moment (its foreign key no longer exists).
            self._votes.rollback()
            raise CampusFindNotFoundError() from None
        if not summary.is_helpful_by_me:
            # Nothing was stored because the review disappeared between our check and the insert.
            self._votes.rollback()
            raise CampusFindNotFoundError()
        self._votes.commit()
        return _to_response(summary)

    # Removes this student's own helpful vote. Removing a vote that does not exist is not an error.
    # Other students' votes are never touched.
    def remove_helpful(self, find_id: uuid.UUID) -> HelpfulVoteResponse:
        campus_find = self._finds.get_visible(find_id, self._user_id, self._campus_id)
        if campus_find is None:
            raise CampusFindNotFoundError()
        self._votes.remove(find_id, self._user_id)
        summary = self._votes.summary(find_id, self._user_id)
        self._votes.commit()
        return _to_response(summary)
