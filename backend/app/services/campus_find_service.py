"""Campus Finds: students share reviews of dishes they really bought, inside their own campus.

A review is saved as "pending" and is shown only to its author until the Repeat-3 rule is met
(the same dish in 3+ separate delivered Swiggy orders from the same restaurant). Then it is published
in the author's campus feed. Swiggy calls happen with NO database transaction open.
"""

import logging
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError

from app.core.config import settings
from app.exceptions.campus_find_exceptions import (
    CampusFindNotFoundError,
    DuplicateCampusFindError,
    PurchaseNotVerifiableError,
    VerificationCooldownError,
    VerificationNotPossibleError,
)
from app.exceptions.swiggy_exceptions import (
    SwiggyAuthRequiredError,
    SwiggyConnectionRequiredError,
    SwiggyError,
    SwiggyRateLimitError,
    SwiggyTimeoutError,
)
from app.models.campus_find import LIVE_DATA_SOURCE, REQUIRED_PURCHASE_COUNT, CampusFind
from app.repositories.campus_find_repository import CampusFindRepository, FeedFilters
from app.repositories.campus_find_vote_repository import CampusFindVoteRepository, VoteSummary
from app.schemas.campus_find_schema import (
    CampusFindActionResponse,
    CampusFindCreate,
    CampusFindFeedResponse,
    CampusFindMineResponse,
    CampusFindOwnerResponse,
    CampusFindResponse,
    CampusFindUpdate,
)
from app.services.campus_find_vote_service import can_receive_votes
from app.services.repeat_purchase_service import DishIdentity, RepeatCount, RepeatPurchaseService

logger = logging.getLogger("uvicorn.error")

# "Trending" counts only helpful votes from this recent period (our own feed only, not any Swiggy ranking).
TRENDING_WINDOW = timedelta(days=7)

# Plain-English explanations for the safe reason codes stored on a review.
REASON_MESSAGES = {
    "REPEAT_VERIFIED": "Repeat-3 verified: this dish was found in at least 3 separate delivered orders.",
    "NEEDS_MORE_PURCHASES": (
        "Waiting for more purchases: the same dish must appear in 3 separate delivered orders from this "
        "restaurant. Only your most recent Swiggy orders (up to 15) can be checked."
    ),
    "MOCK_DATA_NOT_VERIFIABLE": "This review uses mock (demo) data, so it can never be verified or published.",
    "ORIGINAL_PURCHASE_NOT_ACCESSIBLE": (
        "The original purchase is no longer in your recent Swiggy history (or a different Swiggy account is "
        "connected), so it cannot be checked again. The review stays pending."
    ),
    "ORIGINAL_PURCHASE_NOT_VERIFIED": "The original purchase could not be confirmed again. The review stays pending.",
    "PROVIDER_TIMEOUT": "Swiggy did not respond in time. The review stays pending; try again later.",
    "PROVIDER_UNAVAILABLE": "Swiggy could not be reached. The review stays pending; try again later.",
    "PROVIDER_RATE_LIMITED": "Swiggy is limiting requests right now. The review stays pending; check again after the wait.",
    "SWIGGY_CONNECTION_REQUIRED": "Reconnect your Swiggy account, then check again. The review stays pending.",
    "SWIGGY_CONNECTION_CHANGED": "Your Swiggy connection changed during the check. The review stays pending.",
}


# Returns the current time in UTC (timezone-aware).
def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# Picks a safe reason code for a Swiggy problem that happened during re-verification.
def _reason_for_provider_error(error: SwiggyError) -> str:
    if isinstance(error, SwiggyRateLimitError):
        return "PROVIDER_RATE_LIMITED"
    if isinstance(error, SwiggyTimeoutError):
        return "PROVIDER_TIMEOUT"
    if isinstance(error, (SwiggyConnectionRequiredError, SwiggyAuthRequiredError)):
        return "SWIGGY_CONNECTION_REQUIRED"
    return "PROVIDER_UNAVAILABLE"


# Business logic for Campus Finds, for one logged-in student.
class CampusFindService:
    # Needs the repositories, the repeat-purchase checker, and who is asking (user id and their campus).
    def __init__(
        self,
        repository: CampusFindRepository,
        repeat_service: RepeatPurchaseService,
        user_id: uuid.UUID,
        campus_id: uuid.UUID,
        vote_repository: CampusFindVoteRepository,
    ) -> None:
        self._repository = repository
        self._votes = vote_repository
        self._repeat = repeat_service
        self._user_id = user_id
        self._campus_id = campus_id

    # ---------- create ----------

    # Verifies the selected purchase with Swiggy, counts repeat purchases, and saves the review
    # (published right away only if 3+ verified purchases already exist; otherwise pending).
    async def create(self, request: CampusFindCreate) -> CampusFindActionResponse:
        self._repository.end_transaction()  # no transaction stays open during Swiggy calls
        original, count = await self._repeat.verify_new_purchase(request.order_ref, request.item_id, request.dish_name)
        if original.order_total_paise is None:
            raise PurchaseNotVerifiableError(
                "ORDER_TOTAL_UNCONFIRMED",
                "The order total could not be read as a clear rupee amount, so this purchase cannot be shared.",
            )
        if self._repository.has_duplicate(self._user_id, original.restaurant_id, original.dish.normalized_name, original.dish.item_id):
            raise DuplicateCampusFindError()

        now = _utc_now()
        is_live = original.data_source == LIVE_DATA_SOURCE
        verified_count = count.verified_count or 0
        publish = is_live and verified_count >= REQUIRED_PURCHASE_COUNT
        quantity = original.item.quantity if original.item.quantity and original.item.quantity > 0 else None
        campus_find = CampusFind(
            user_id=self._user_id,
            campus_id=self._campus_id,
            purchase_fingerprint=original.fingerprint,
            restaurant_id=original.restaurant_id,
            restaurant_name=original.restaurant_name,
            item_id=original.item.item_id,
            dish_name=original.item.name,
            normalized_dish_name=original.dish.normalized_name,
            quantity=quantity,
            items=[{"dish_name": original.item.name, "quantity": quantity, "is_veg": original.item.is_veg}],
            order_total_paise=original.order_total_paise,
            # The shown line price is a per-unit price only when exactly one unit was bought.
            item_price_paise=original.item.line_price_paise if quantity == 1 else None,
            discount_paise=original.discount_paise,
            rating=request.rating,
            review=request.review,
            status="published" if publish else "pending",
            verified_purchase=is_live,
            verified_purchase_count=verified_count if is_live else 0,
            required_purchase_count=REQUIRED_PURCHASE_COUNT,
            repeat_purchase_verified=publish,
            verification_method=count.method if is_live else None,
            verification_reason=count.reason,
            data_source=original.data_source,
            verified_at=now if is_live else None,
            last_verification_at=now,
            published_at=now if publish else None,
        )
        try:
            self._repository.add(campus_find)
            self._repository.commit()
        except IntegrityError as error:
            self._repository.rollback()
            if "uq_campus_finds_" in str(error.orig):
                raise DuplicateCampusFindError() from None  # a second request for the same dish won the race
            raise
        message = (
            "Repeat purchase verification completed. Your review is published in your campus feed."
            if publish else "Review saved as pending. It will be published after 3 verified purchases of this dish."
        )
        return self._action_response(campus_find, message)

    # ---------- re-verify ----------

    # Re-runs Repeat-3 verification for the author's pending review and publishes it if the rule is now met.
    # The count is recalculated from the current history; it is never simply increased.
    async def verify(self, find_id: uuid.UUID) -> CampusFindActionResponse:
        campus_find = self._repository.get_owned(find_id, self._user_id)
        if campus_find is None:
            raise CampusFindNotFoundError()
        if campus_find.status == "published":
            return self._action_response(campus_find, "This review is already published. Nothing was changed.")
        if campus_find.data_source != LIVE_DATA_SOURCE:
            raise VerificationNotPossibleError("MOCK_DATA_NOT_VERIFIABLE", REASON_MESSAGES["MOCK_DATA_NOT_VERIFIABLE"])
        if self._repeat.data_source != LIVE_DATA_SOURCE:
            raise VerificationNotPossibleError(
                "LIVE_MODE_REQUIRED", "This review uses live Swiggy data; the server is running in mock mode."
            )
        self._repeat.require_connection()

        now = _utc_now()
        cooldown = settings.CAMPUS_FIND_VERIFY_COOLDOWN_SECONDS
        if not self._repository.claim_verification(find_id, self._user_id, now, cooldown):
            self._repository.rollback()
            raise VerificationCooldownError(self._seconds_left(campus_find.last_verification_at, now, cooldown))
        # Copy what we need, then commit: the claim is saved and no transaction is open during Swiggy calls.
        fingerprint, restaurant_id = campus_find.purchase_fingerprint, campus_find.restaurant_id
        dish = DishIdentity(campus_find.item_id, campus_find.normalized_dish_name)
        self._repository.commit()

        try:
            result = await self._repeat.reverify(fingerprint, restaurant_id, dish)
        except SwiggyError as error:
            self._save_reason(find_id, _reason_for_provider_error(error))
            raise
        except VerificationNotPossibleError as error:
            self._save_reason(find_id, error.code)
            raise
        updated, published_now = self._save_result(find_id, result)
        if published_now:
            message = "Repeat purchase verification completed."
        elif updated.status == "published":
            message = "This review is already published. Nothing was changed."
        else:
            message = REASON_MESSAGES.get(result.reason, "Verification finished. The review stays pending.")
        return self._action_response(updated, message)

    # Writes a verification result under a row lock; publishes only when the Repeat-3 rule is met.
    # The stored count is replaced by the new count (never incremented). Returns (review, published now?).
    def _save_result(self, find_id: uuid.UUID, result: RepeatCount) -> tuple[CampusFind, bool]:
        campus_find = self._repository.lock_owned(find_id, self._user_id)
        if campus_find is None:  # deleted while we were talking to Swiggy
            self._repository.rollback()
            raise CampusFindNotFoundError()
        published_now = False
        if campus_find.status == "pending":
            campus_find.verification_reason = result.reason
            if result.verified_count is not None:  # None = could not be calculated; keep the last count
                campus_find.verified_purchase_count = result.verified_count
                campus_find.verification_method = result.method
                if result.verified_count >= campus_find.required_purchase_count:
                    campus_find.status = "published"
                    campus_find.repeat_purchase_verified = True
                    campus_find.published_at = _utc_now()
                    published_now = True
        self._repository.commit()
        return campus_find, published_now

    # Stores a safe reason code after a failed attempt; the review stays pending and its count is unchanged.
    def _save_reason(self, find_id: uuid.UUID, reason: str) -> None:
        campus_find = self._repository.lock_owned(find_id, self._user_id)
        if campus_find is not None and campus_find.status == "pending":
            campus_find.verification_reason = reason
        self._repository.commit()

    # Works out how many seconds remain before another verification is allowed.
    @staticmethod
    def _seconds_left(last: datetime | None, now: datetime, cooldown: int) -> int:
        if last is None:
            return 1
        return max(1, int(cooldown - (now - last).total_seconds()) + 1)

    # ---------- read, edit, delete ----------

    # Returns one page of the student's campus feed (published, repeat-verified posts only), with vote numbers.
    # For "trending", only votes from the last 7 days decide the order.
    def list_feed(self, filters: FeedFilters) -> CampusFindFeedResponse:
        trending_since = _utc_now() - TRENDING_WINDOW
        rows, total = self._repository.list_feed(self._campus_id, self._user_id, filters, trending_since)
        return CampusFindFeedResponse(
            items=[self._public_response(row, votes) for row, votes in rows],
            total=total, limit=filters.limit, offset=filters.offset, sort=filters.sort,  # type: ignore[arg-type]
        )

    # Returns the student's own reviews, pending and published, with verification progress and vote numbers.
    def list_mine(self, status: str | None) -> CampusFindMineResponse:
        rows = self._repository.list_for_user(self._user_id, status)
        return CampusFindMineResponse(items=[self._owner_response(row, votes) for row, votes in rows], count=len(rows))

    # Returns one review if this student may see it (their own, or published in their campus); else not found.
    def get(self, find_id: uuid.UUID) -> CampusFindResponse:
        campus_find = self._repository.get_visible(find_id, self._user_id, self._campus_id)
        if campus_find is None:
            raise CampusFindNotFoundError()
        votes = self._votes_for(campus_find)
        if campus_find.user_id == self._user_id:
            return self._owner_response(campus_find, votes)
        return self._public_response(campus_find, votes)

    # Lets the author change only the rating and review text. Purchase data and verification stay as they are.
    def update(self, find_id: uuid.UUID, changes: CampusFindUpdate) -> CampusFindOwnerResponse:
        campus_find = self._repository.lock_owned(find_id, self._user_id)
        if campus_find is None:
            self._repository.rollback()
            raise CampusFindNotFoundError()
        if changes.rating is not None:
            campus_find.rating = changes.rating
        if changes.review is not None:
            campus_find.review = changes.review
        self._repository.commit()
        return self._owner_response(campus_find, self._votes_for(campus_find))

    # Lets the author delete their review, together with its stored purchase evidence (fingerprint, prices).
    # Its helpful votes are deleted automatically by the database (ON DELETE CASCADE).
    def delete(self, find_id: uuid.UUID) -> None:
        campus_find = self._repository.get_owned(find_id, self._user_id)
        if campus_find is None:
            raise CampusFindNotFoundError()
        self._repository.delete(campus_find)
        self._repository.commit()

    # ---------- response builders ----------

    # Looks up the vote numbers of one review for this student (a pending review has none, so no query).
    def _votes_for(self, campus_find: CampusFind) -> VoteSummary:
        if not can_receive_votes(campus_find):
            return VoteSummary()
        return self._votes.summary(campus_find.id, self._user_id)

    # Builds the public view of a review (no fingerprint, no email, no raw order id, no voter identities).
    def _public_response(self, campus_find: CampusFind, votes: VoteSummary) -> CampusFindResponse:
        return CampusFindResponse(**self._public_fields(campus_find, votes))

    # Builds the author's view, with verification progress and a plain-English reason.
    def _owner_response(self, campus_find: CampusFind, votes: VoteSummary) -> CampusFindOwnerResponse:
        return CampusFindOwnerResponse(**self._public_fields(campus_find, votes), **self._owner_fields(campus_find))

    # Builds the answer for create/verify: the author's view plus a message.
    def _action_response(self, campus_find: CampusFind, message: str) -> CampusFindActionResponse:
        return CampusFindActionResponse(
            **self._public_fields(campus_find, self._votes_for(campus_find)),
            **self._owner_fields(campus_find),
            message=message,
        )

    # Collects the fields that are safe to show to anyone in the same campus.
    # Vote numbers are shown only for published reviews; a pending review always shows 0 and False.
    def _public_fields(self, campus_find: CampusFind, votes: VoteSummary) -> dict:
        first_item = campus_find.items[0] if campus_find.items else {}
        if not can_receive_votes(campus_find):
            votes = VoteSummary()
        return {
            "id": campus_find.id, "restaurant_id": campus_find.restaurant_id,
            "restaurant_name": campus_find.restaurant_name, "dish_name": campus_find.dish_name,
            "quantity": campus_find.quantity, "is_veg": first_item.get("is_veg"),
            "rating": campus_find.rating, "review": campus_find.review, "status": campus_find.status,
            "verified_purchase": campus_find.verified_purchase,
            "verified_purchase_count": campus_find.verified_purchase_count,
            "required_purchase_count": campus_find.required_purchase_count,
            "repeat_purchase_verified": campus_find.repeat_purchase_verified,
            "verification_method": campus_find.verification_method, "data_source": campus_find.data_source,
            "item_price_paise": campus_find.item_price_paise, "order_total_paise": campus_find.order_total_paise,
            "discount_paise": campus_find.discount_paise, "is_mine": campus_find.user_id == self._user_id,
            "helpful_count": votes.helpful_count, "is_helpful_by_me": votes.is_helpful_by_me,
            "published_at": campus_find.published_at, "created_at": campus_find.created_at,
            "updated_at": campus_find.updated_at,
        }

    # Collects the author-only verification fields.
    @staticmethod
    def _owner_fields(campus_find: CampusFind) -> dict:
        return {
            "verification_reason": campus_find.verification_reason,
            "verification_message": REASON_MESSAGES.get(campus_find.verification_reason or ""),
            "verified_at": campus_find.verified_at,
            "last_verification_at": campus_find.last_verification_at,
        }
