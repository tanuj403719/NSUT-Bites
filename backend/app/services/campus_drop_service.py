"""Campus Drops: scheduled pickup slots where students of one campus group their orders from one restaurant.

Joining records ORDERING INTENT only (no order, no payment). The delivery is simulated: no Swiggy order,
restaurant agreement or delivery partner is arranged. No Swiggy call is made anywhere in this service.

Revised participation rule: target_participants is an efficiency goal, NOT a minimum. After the booking
cutoff an operator finalizes the drop: 1 or more participants -> "locked" (the group goes ahead with
everyone who joined), 0 participants -> "closed_empty". A drop is never cancelled because of low demand;
"cancelled" is only for exceptional operational reasons given by an operator.

Task 07: finalizing a locked drop also freezes each confirmed basket's SIMULATED bill (food subtotal +
an equal share of the drop's hypothetical delivery fee). Leaving un-confirms the student's basket.

Every change (join, leave, finalize, cancel) locks only that drop's row (SELECT ... FOR UPDATE) in a short
transaction, so capacity can never be exceeded and other drops are not blocked.
"""

import uuid
from datetime import datetime, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlalchemy.exc import IntegrityError

from app.core.config import settings

from app.exceptions.campus_drop_exceptions import (
    BookingClosedError,
    CampusDropFullError,
    CampusDropNotFoundError,
    CutoffNotReachedError,
    DuplicateCampusDropError,
    InvalidDropScheduleError,
    InvalidDropTransitionError,
    PickupPointInactiveError,
    PickupPointNotFoundError,
    PickupWindowExpiredError,
)
from app.models.campus_drop import CampusDrop
from app.models.campus_drop_participant import CampusDropParticipant
from app.repositories.campus_drop_basket_repository import CampusDropBasketRepository
from app.repositories.campus_drop_participant_repository import CampusDropParticipantRepository
from app.repositories.campus_drop_repository import CampusDropRepository, DropFilters, DropView
from app.repositories.campus_pickup_point_repository import CampusPickupPointRepository
from app.schemas.campus_drop_schema import (
    CampusDropActionResponse,
    CampusDropCancel,
    CampusDropCreate,
    CampusDropListResponse,
    CampusDropMineResponse,
    CampusDropResponse,
    DropPickupPoint,
)
from app.services.campus_actor import DEFAULT_CAMPUS_TIMEZONE, CampusActor, require_operator
from app.services.campus_drop_billing import freeze_eligible_baskets, unconfirm_basket_after_leave

# Restaurant details typed in by an operator are not independently verified with Swiggy.
OPERATOR_CONFIGURED_SOURCE = "operator_configured"


# Returns the current time in UTC (timezone-aware). Tests replace this to "move the clock".
def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# Returns the campus time zone, falling back to Asia/Kolkata if the stored name is unknown.
def _zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(DEFAULT_CAMPUS_TIMEZONE)


# True if students can join or leave right now: the drop is open AND the cutoff has not passed.
# The time is always checked, so an "open" status that is out of date can never allow late changes.
def is_booking_open(drop: CampusDrop, now: datetime) -> bool:
    return drop.status == "open" and now < drop.booking_cutoff


# Explains in plain English what a drop's status means for the student.
def _status_message(drop: CampusDrop, participant_count: int, booking_open: bool) -> str:
    if drop.status == "open" and booking_open:
        return "Booking is open until the cutoff. Joining shows ordering intent only."
    if drop.status == "open":
        return "The booking cutoff has passed. Joining and leaving are closed; waiting for an operator to finalize."
    if drop.status == "locked":
        return (
            f"Booking closed. The group goes ahead with all {participant_count} participant(s), whether or not "
            "the target was reached. Simulated: no Swiggy order or delivery has been arranged."
        )
    if drop.status == "closed_empty":
        return "Nobody joined before the cutoff, so this slot was closed. No order coordination is needed."
    return "Cancelled by a campus operator for an exceptional operational reason (see cancellation_reason)."


# Business rules for Campus Drops, for one logged-in user.
class CampusDropService:
    # Needs the repositories and who is asking (user, campus, role and time zone come from the login).
    # All repositories must share one database session, so a change and its row lock are one transaction.
    def __init__(
        self,
        drop_repository: CampusDropRepository,
        participant_repository: CampusDropParticipantRepository,
        pickup_point_repository: CampusPickupPointRepository,
        actor: CampusActor,
        basket_repository: CampusDropBasketRepository,
    ) -> None:
        self._drops = drop_repository
        self._participants = participant_repository
        self._pickup_points = pickup_point_repository
        self._actor = actor
        self._baskets = basket_repository
        self._zone = _zone(actor.timezone_name)

    # ---------- reading (never changes the database) ----------

    # Returns one page of the user's campus drops, with live counts. Reading never changes any status.
    def list_drops(self, filters: DropFilters) -> CampusDropListResponse:
        views, total = self._drops.list_views(self._actor.campus_id, self._actor.user_id, filters)
        now = _utc_now()
        return CampusDropListResponse(
            items=[self._response(view, now) for view in views], total=total, limit=filters.limit, offset=filters.offset
        )

    # Returns the drops the student is currently in.
    def list_mine(self) -> CampusDropMineResponse:
        views = self._drops.list_joined_by(self._actor.campus_id, self._actor.user_id)
        now = _utc_now()
        return CampusDropMineResponse(items=[self._response(view, now) for view in views], count=len(views))

    # Returns one drop of the user's campus; drops of other campuses look like "not found".
    def get(self, drop_id: uuid.UUID) -> CampusDropResponse:
        view = self._drops.get_view(drop_id, self._actor.campus_id, self._actor.user_id)
        if view is None:
            raise CampusDropNotFoundError()
        return self._response(view, _utc_now())

    # ---------- operator: create ----------

    # Lets an operator create a drop on THEIR campus at one of its active pickup points.
    # The restaurant source is set here (never by the client): operator-typed details are "operator_configured".
    # The hypothetical group delivery fee is the operator's value or the configured default (Rs 60).
    def create(self, request: CampusDropCreate) -> CampusDropActionResponse:
        require_operator(self._actor)
        if request.booking_cutoff <= _utc_now():
            raise InvalidDropScheduleError("BOOKING_CUTOFF_IN_PAST", "booking_cutoff must be in the future.")
        pickup_point = self._pickup_points.get_for_campus(request.pickup_point_id, self._actor.campus_id)
        if pickup_point is None:
            raise PickupPointNotFoundError()
        if not pickup_point.is_active:
            raise PickupPointInactiveError()
        if self._drops.active_slot_exists(
            request.restaurant_id, pickup_point.id, request.pickup_start, request.pickup_end
        ):
            raise DuplicateCampusDropError()
        drop = CampusDrop(
            campus_id=self._actor.campus_id, pickup_point_id=pickup_point.id, restaurant_id=request.restaurant_id,
            restaurant_name=request.restaurant_name, restaurant_source=OPERATOR_CONFIGURED_SOURCE,
            title=request.title, booking_cutoff=request.booking_cutoff, pickup_start=request.pickup_start,
            pickup_end=request.pickup_end, target_participants=request.target_participants,
            capacity=request.capacity, status="open", created_by=self._actor.user_id,
            estimated_delivery_fee_paise=(
                request.estimated_delivery_fee_paise if request.estimated_delivery_fee_paise is not None
                else settings.CAMPUS_DROP_DEFAULT_DELIVERY_FEE_PAISE
            ),
        )
        try:
            self._drops.add(drop)
            self._drops.commit()
        except IntegrityError as error:
            self._drops.rollback()
            if "uq_campus_drops_active_slot" in str(error.orig):
                raise DuplicateCampusDropError() from None  # a simultaneous request for the same slot won
            if "fk_campus_drops_pickup_point_same_campus" in str(error.orig):
                raise PickupPointNotFoundError() from None
            raise
        return self._action(drop.id, "Campus Drop created. Students of your campus can join until the booking cutoff.")

    # ---------- students: join and leave ----------

    # Adds the student to the drop (or brings back their earlier "left" place) if booking is open
    # and a place is free. Joining twice never takes a second place.
    def join(self, drop_id: uuid.UUID) -> CampusDropActionResponse:
        drop = self._lock(drop_id)
        now = _utc_now()
        self._require_booking_open(drop, now)
        participant = self._participants.get(drop_id, self._actor.user_id)
        if participant is not None and participant.status == "joined":
            self._drops.rollback()  # nothing to change; release the lock
            return self._action(drop_id, "You have already joined this drop. Nothing changed.")
        if self._participants.count_joined(drop_id) >= drop.capacity:
            self._drops.rollback()
            raise CampusDropFullError()
        if participant is None:
            self._participants.add(CampusDropParticipant(
                campus_drop_id=drop_id, user_id=self._actor.user_id, status="joined", joined_at=now
            ))
        else:  # rejoining after leaving: reuse the same row (one row per student per drop)
            participant.status, participant.joined_at, participant.left_at = "joined", now, None
        self._drops.commit()
        return self._action(drop_id, "You joined this Campus Drop. This records your ordering intent; it is not an order.")

    # Removes the student from the drop before the cutoff and frees their place. A confirmed basket goes back
    # to draft, so the student is no longer counted in the delivery split.
    # Leaving again (or without having joined) changes nothing and frees no extra place.
    def leave(self, drop_id: uuid.UUID) -> CampusDropActionResponse:
        drop = self._lock(drop_id)
        now = _utc_now()
        self._require_booking_open(drop, now)
        participant = self._participants.get(drop_id, self._actor.user_id)
        if participant is None or participant.status != "joined":
            self._drops.rollback()
            return self._action(drop_id, "You are not in this drop. Nothing changed.")
        participant.status, participant.left_at = "left", now
        unconfirm_basket_after_leave(self._baskets, participant.id)
        self._drops.commit()
        return self._action(drop_id, "You left this Campus Drop. Your place is free for another student.")

    # ---------- operator: finalize and cancel ----------

    # Closes booking after the cutoff. 1+ participants -> locked (goes ahead with everyone, even below target);
    # 0 -> closed_empty. An expired pickup window is refused. Repeating it is safe: nothing changes again.
    # When locking, every confirmed non-empty basket of a joined student gets a frozen SIMULATED bill, all in the
    # same transaction as the status change. Drafts get no bill. Zero confirmed baskets is reported clearly.
    def finalize(self, drop_id: uuid.UUID) -> CampusDropActionResponse:
        require_operator(self._actor)
        drop = self._lock(drop_id)
        if drop.status in ("locked", "closed_empty"):
            self._drops.rollback()
            return self._action(drop_id, "This drop is already finalized. Nothing changed.")
        if drop.status == "cancelled":
            self._drops.rollback()
            raise InvalidDropTransitionError("DROP_CANCELLED", "A cancelled drop cannot be finalized.")
        now = _utc_now()
        if now < drop.booking_cutoff:
            self._drops.rollback()
            raise CutoffNotReachedError()
        participant_count = self._participants.count_joined(drop_id)
        if participant_count == 0:
            drop.status, drop.finalized_basket_count = "closed_empty", 0
            self._drops.commit()
            return self._action(drop_id, "Nobody joined, so the slot was closed. No order coordination is needed.")
        if now >= drop.pickup_end:
            self._drops.rollback()
            raise PickupWindowExpiredError()
        drop.status, drop.locked_at = "locked", now
        billed_count = freeze_eligible_baskets(self._baskets, drop, now)
        self._drops.commit()
        target_text = (
            "The target was reached." if participant_count >= drop.target_participants
            else "The target was not reached, but the drop still goes ahead with every student who joined."
        )
        basket_text = (
            f"{billed_count} confirmed basket(s) received a frozen simulated bill." if billed_count
            else "No student confirmed a non-empty basket, so no simulated bills were created (0 finalized baskets)."
        )
        return self._action(
            drop_id,
            f"Drop locked with {participant_count} participant(s). {target_text} {basket_text} "
            "Simulated: no Swiggy order was placed, no payment was taken and no delivery partner was assigned.",
        )

    # Cancels an open or locked drop for an exceptional operational reason (required). Low demand is never
    # a reason, and nothing cancels a drop automatically.
    def cancel(self, drop_id: uuid.UUID, request: CampusDropCancel) -> CampusDropActionResponse:
        require_operator(self._actor)
        drop = self._lock(drop_id)
        if drop.status == "cancelled":
            self._drops.rollback()
            raise InvalidDropTransitionError("DROP_ALREADY_CANCELLED", "This drop is already cancelled.")
        if drop.status == "closed_empty":
            self._drops.rollback()
            raise InvalidDropTransitionError(
                "DROP_CLOSED_EMPTY", "This drop was closed because nobody joined; there is nothing to cancel."
            )
        drop.status, drop.cancellation_reason = "cancelled", request.reason
        self._drops.commit()
        return self._action(drop_id, "Campus Drop cancelled for an operational reason.")

    # ---------- helpers ----------

    # Locks the drop row of the user's campus, or reports "not found" (other campuses look the same).
    def _lock(self, drop_id: uuid.UUID) -> CampusDrop:
        drop = self._drops.lock_for_campus(drop_id, self._actor.campus_id)
        if drop is None:
            self._drops.rollback()
            raise CampusDropNotFoundError()
        return drop

    # Refuses joining/leaving unless the drop is open and the cutoff has not passed (releases the lock first).
    def _require_booking_open(self, drop: CampusDrop, now: datetime) -> None:
        if is_booking_open(drop, now):
            return
        self._drops.rollback()
        if drop.status != "open":
            raise BookingClosedError(f"DROP_{drop.status.upper()}", f"This drop is {drop.status}; booking is closed.")
        raise BookingClosedError("BOOKING_CUTOFF_PASSED", "The booking cutoff has passed; you can no longer join or leave.")

    # Reads the drop again after a change and builds the answer with a message.
    def _action(self, drop_id: uuid.UUID, message: str) -> CampusDropActionResponse:
        view = self._drops.get_view(drop_id, self._actor.campus_id, self._actor.user_id)
        if view is None:
            raise CampusDropNotFoundError()
        return CampusDropActionResponse(**self._response(view, _utc_now()).model_dump(), message=message)

    # Builds the student-facing view of a drop. Counts come from real "joined" rows, never from the client.
    def _response(self, view: DropView, now: datetime) -> CampusDropResponse:
        drop, point, count = view.drop, view.pickup_point, view.participant_count
        booking_open = is_booking_open(drop, now)
        remaining = max(0, drop.capacity - count)
        utc = timezone.utc
        return CampusDropResponse(
            id=drop.id, title=drop.title, restaurant_id=drop.restaurant_id, restaurant_name=drop.restaurant_name,
            restaurant_source=drop.restaurant_source,  # type: ignore[arg-type]
            pickup_point=DropPickupPoint(
                id=point.id, name=point.name, description=point.description,
                latitude=float(point.latitude), longitude=float(point.longitude),
            ),
            booking_cutoff=drop.booking_cutoff.astimezone(utc), pickup_start=drop.pickup_start.astimezone(utc),
            pickup_end=drop.pickup_end.astimezone(utc), timezone=self._zone.key,
            booking_cutoff_local=drop.booking_cutoff.astimezone(self._zone),
            pickup_start_local=drop.pickup_start.astimezone(self._zone),
            pickup_end_local=drop.pickup_end.astimezone(self._zone),
            participant_count=count, target_participants=drop.target_participants,
            target_reached=count >= drop.target_participants, capacity=drop.capacity, remaining_capacity=remaining,
            status=drop.status,  # type: ignore[arg-type]
            status_message=_status_message(drop, count, booking_open), booking_open=booking_open,
            is_joined_by_me=view.is_joined_by_me,
            can_join=booking_open and not view.is_joined_by_me and remaining > 0,
            cancellation_reason=drop.cancellation_reason,
            locked_at=drop.locked_at.astimezone(utc) if drop.locked_at else None,
            estimated_delivery_fee_paise=drop.estimated_delivery_fee_paise,
            finalized_basket_count=drop.finalized_basket_count,
        )
