"""Simulated menus and per-student food baskets for Campus Drops (Task 07).

- Operators add dishes to a drop's local SIMULATED menu (prices in paise with a known unit). Nothing is copied
  from Swiggy: a live Swiggy menu price has no documented unit, so it is never turned into a bill.
- Each joined student has their own basket. Names and prices are copied from the drop's menu by the server;
  the client only sends dish ids and quantities.
- Confirming a basket is explicit agreement to take part in the simulation; any later edit makes it a draft again.
- Every change locks the drop row first (the same lock as join, leave and finalize), so a basket can never
  change while its drop is being finalized. Transactions are short and no Swiggy call is ever made here.
"""

import uuid
from datetime import datetime

from app.exceptions.campus_drop_exceptions import (
    BookingClosedError,
    CampusDropNotFoundError,
    EmptyBasketError,
    MenuItemNotInDropError,
    MenuItemUnavailableError,
    NotJoinedError,
)
from app.models.campus_drop import CampusDrop
from app.models.campus_drop_basket import CampusDropBasket
from app.models.campus_drop_basket_item import CampusDropBasketItem
from app.models.campus_drop_menu_item import CampusDropMenuItem
from app.models.campus_drop_participant import CampusDropParticipant
from app.repositories.campus_drop_basket_repository import CampusDropBasketRepository
from app.repositories.campus_drop_menu_repository import CampusDropMenuRepository
from app.repositories.campus_drop_participant_repository import CampusDropParticipantRepository
from app.repositories.campus_drop_repository import CampusDropRepository
from app.schemas.campus_drop_basket_schema import (
    BasketConfirmRequest,
    BasketItemResponse,
    BasketReplaceRequest,
    BasketResponse,
    MenuItemCreate,
    MenuItemResponse,
    MenuListResponse,
)
from app.services import campus_drop_service
from app.services.campus_actor import CampusActor, require_operator
from app.services.campus_drop_service import is_booking_open
from app.services.delivery_cost import share_at_position

# Dishes typed in by an operator: a simulation assumption, never a verified Swiggy price.
OPERATOR_SIMULATED_SOURCE = "operator_simulated"


# Returns the current UTC time from the Campus Drop service clock (tests move that one clock for both services).
def _utc_now() -> datetime:
    return campus_drop_service._utc_now()


# Business rules for a drop's simulated menu and the logged-in student's own basket.
class CampusDropBasketService:
    # Needs the repositories (sharing one database session) and who is asking (from the login).
    def __init__(
        self,
        drop_repository: CampusDropRepository,
        participant_repository: CampusDropParticipantRepository,
        menu_repository: CampusDropMenuRepository,
        basket_repository: CampusDropBasketRepository,
        actor: CampusActor,
    ) -> None:
        self._drops = drop_repository
        self._participants = participant_repository
        self._menu = menu_repository
        self._baskets = basket_repository
        self._actor = actor

    # ---------- menu ----------

    # Returns a drop's simulated menu. Students see only available dishes; operators also see unavailable ones.
    def list_menu(self, drop_id: uuid.UUID) -> MenuListResponse:
        drop = self._get_drop(drop_id)
        items = self._menu.list_for_drop(drop.id, available_only=not self._actor.is_operator)
        return MenuListResponse(
            campus_drop_id=drop.id, restaurant_name=drop.restaurant_name,
            items=[_menu_item_response(item) for item in items], count=len(items),
        )

    # Lets an operator add a dish to the simulated menu of an open drop on THEIR campus, before the cutoff.
    # The data source is always set here to "operator_simulated" (never verified by Swiggy).
    def add_menu_item(self, drop_id: uuid.UUID, request: MenuItemCreate) -> MenuItemResponse:
        require_operator(self._actor)
        drop = self._get_drop(drop_id)
        if not is_booking_open(drop, _utc_now()):
            raise BookingClosedError(
                "MENU_CLOSED", "Dishes can only be added while the drop is open and before the booking cutoff."
            )
        item = CampusDropMenuItem(
            campus_drop_id=drop.id, provider_item_id=request.provider_item_id, name=request.name,
            description=request.description, price_paise=request.price_paise, is_veg=request.is_veg,
            is_available=request.is_available, data_source=OPERATOR_SIMULATED_SOURCE,
        )
        self._menu.add(item)
        self._drops.commit()
        return _menu_item_response(item)

    # ---------- the student's own basket ----------

    # Returns the logged-in student's own basket in this drop (or an empty "not_created" answer).
    # Nobody can read another student's basket: it is always looked up from the login.
    def get_basket(self, drop_id: uuid.UUID) -> BasketResponse:
        drop = self._get_drop(drop_id)
        participant = self._participants.get(drop.id, self._actor.user_id)
        basket = self._baskets.get_for_participant(participant.id) if participant else None
        return self._basket_response(drop, participant, basket)

    # Creates or replaces the student's basket with the given dishes and quantities. Names and prices are
    # copied from THIS drop's menu by the server. Any real change to a confirmed basket makes it a draft again.
    def replace_basket(self, drop_id: uuid.UUID, request: BasketReplaceRequest) -> BasketResponse:
        drop = self._lock(drop_id)
        self._require_basket_changes_open(drop)
        participant = self._require_joined(drop.id)
        requested_ids = [line.menu_item_id for line in request.items]
        menu_items = self._menu.get_many_for_drop(drop.id, requested_ids)
        if len(menu_items) != len(requested_ids):
            self._drops.rollback()
            raise MenuItemNotInDropError()
        for menu_item in menu_items.values():
            if not menu_item.is_available:
                self._drops.rollback()
                raise MenuItemUnavailableError(menu_item.name)

        wanted = {line.menu_item_id: (line.quantity, menu_items[line.menu_item_id].price_paise)
                  for line in request.items}
        basket = self._baskets.get_for_participant(participant.id)
        if basket is not None:
            saved = {line.menu_item_id: (line.quantity, line.unit_price_paise)
                     for line in self._baskets.items_of(basket.id)}
            if saved == wanted:
                self._drops.rollback()  # nothing to change; release the lock
                return self._basket_response(drop, participant, basket, "Your basket already has these items. Nothing changed.")
        else:
            basket = self._baskets.add(CampusDropBasket(participant_id=participant.id, status="draft"))

        lines = [
            CampusDropBasketItem(
                basket_id=basket.id, menu_item_id=menu_item_id, item_name=menu_items[menu_item_id].name,
                quantity=quantity, unit_price_paise=unit_price, line_total_paise=quantity * unit_price,
            )
            for menu_item_id, (quantity, unit_price) in wanted.items()
        ]
        self._baskets.replace_items(basket.id, lines)
        basket.food_subtotal_paise = sum(line.line_total_paise for line in lines)
        was_confirmed = basket.status == "confirmed"
        basket.status, basket.confirmed_at = "draft", None
        self._drops.commit()
        message = (
            "Basket updated. It was confirmed before, so it is a draft again: confirm it to be counted."
            if was_confirmed else "Basket saved as a draft. Confirm it to be counted in the delivery split."
        )
        return self._basket_response(drop, participant, basket, message)

    # Confirms the student's non-empty basket: explicit agreement to take part in the SIMULATION (no order,
    # no payment). Confirming again changes nothing. The request schema only accepts confirm_simulation=true.
    def confirm_basket(self, drop_id: uuid.UUID, request: BasketConfirmRequest) -> BasketResponse:
        drop = self._lock(drop_id)
        self._require_basket_changes_open(drop)
        participant = self._require_joined(drop.id)
        basket = self._baskets.get_for_participant(participant.id)
        if basket is None or not self._baskets.items_of(basket.id):
            self._drops.rollback()
            raise EmptyBasketError()
        if basket.status == "confirmed":
            self._drops.rollback()
            return self._basket_response(drop, participant, basket, "Your basket is already confirmed. Nothing changed.")
        basket.status, basket.confirmed_at = "confirmed", _utc_now()
        self._drops.commit()
        return self._basket_response(
            drop, participant, basket, "Basket confirmed for the simulation. You are counted in the delivery split."
        )

    # Removes the student's OWN basket before the cutoff (it then no longer counts). Safe to repeat.
    def delete_basket(self, drop_id: uuid.UUID) -> BasketResponse:
        drop = self._lock(drop_id)
        self._require_basket_changes_open(drop)
        participant = self._participants.get(drop.id, self._actor.user_id)
        basket = self._baskets.get_for_participant(participant.id) if participant else None
        if basket is None:
            self._drops.rollback()
            return self._basket_response(drop, participant, None, "You have no basket in this drop. Nothing changed.")
        self._baskets.delete(basket)
        self._drops.commit()
        return self._basket_response(drop, participant, None, "Your basket was removed.")

    # ---------- helpers ----------

    # Reads one drop of the user's campus (no lock); other campuses look like "not found".
    def _get_drop(self, drop_id: uuid.UUID) -> CampusDrop:
        drop = self._drops.get_for_campus(drop_id, self._actor.campus_id)
        if drop is None:
            raise CampusDropNotFoundError()
        return drop

    # Locks the drop row of the user's campus (the same lock as join/leave/finalize), or reports "not found".
    def _lock(self, drop_id: uuid.UUID) -> CampusDrop:
        drop = self._drops.lock_for_campus(drop_id, self._actor.campus_id)
        if drop is None:
            self._drops.rollback()
            raise CampusDropNotFoundError()
        return drop

    # Refuses basket changes unless the drop is open and the cutoff has not passed (releases the lock first).
    def _require_basket_changes_open(self, drop: CampusDrop) -> None:
        if is_booking_open(drop, _utc_now()):
            return
        self._drops.rollback()
        if drop.status != "open":
            raise BookingClosedError(
                f"DROP_{drop.status.upper()}", f"This drop is {drop.status}; baskets can no longer be changed."
            )
        raise BookingClosedError(
            "BOOKING_CUTOFF_PASSED", "The booking cutoff has passed; baskets can no longer be changed."
        )

    # Returns the student's "joined" participation row, or refuses (releases the lock first).
    def _require_joined(self, drop_id: uuid.UUID) -> CampusDropParticipant:
        participant = self._participants.get(drop_id, self._actor.user_id)
        if participant is None or participant.status != "joined":
            self._drops.rollback()
            raise NotJoinedError()
        return participant

    # Builds the student's basket answer, with a provisional or finalized delivery estimate when one applies.
    def _basket_response(
        self,
        drop: CampusDrop,
        participant: CampusDropParticipant | None,
        basket: CampusDropBasket | None,
        message: str | None = None,
    ) -> BasketResponse:
        is_joined = participant is not None and participant.status == "joined"
        booking_open = is_booking_open(drop, _utc_now())
        lines = self._baskets.items_of(basket.id) if basket else []
        fee = drop.estimated_delivery_fee_paise
        drop_finalized = drop.status in ("locked", "closed_empty") and drop.finalized_basket_count is not None
        eligible_ids = [] if drop_finalized else [b.id for b in self._baskets.eligible_for_drop(drop.id)]
        counted = drop.finalized_basket_count if drop_finalized else len(eligible_ids)

        share: int | None = None
        total: int | None = None
        estimate = "none"
        if drop.status == "cancelled":
            pass  # a cancelled drop has no bill, even if one was frozen earlier
        elif basket is not None and basket.status == "finalized":
            share, total, estimate = basket.delivery_share_paise, basket.estimated_total_paise, "finalized"
        elif basket is not None and basket.id in eligible_ids and drop.status == "open":
            share = share_at_position(fee, len(eligible_ids), eligible_ids.index(basket.id))
            total, estimate = basket.food_subtotal_paise + share, "provisional"

        return BasketResponse(
            campus_drop_id=drop.id,
            status=basket.status if basket else "not_created",  # type: ignore[arg-type]
            items=[BasketItemResponse(
                menu_item_id=line.menu_item_id, item_name=line.item_name, quantity=line.quantity,
                unit_price_paise=line.unit_price_paise, line_total_paise=line.line_total_paise,
            ) for line in lines],
            item_count=sum(line.quantity for line in lines),
            food_subtotal_paise=basket.food_subtotal_paise if basket else 0,
            estimated_delivery_share_paise=share, estimated_total_paise=total,
            estimate_status=estimate,  # type: ignore[arg-type]
            confirmed_participant_count=counted, group_delivery_fee_paise=fee,
            is_joined=is_joined, included_in_delivery_split=estimate != "none",
            can_edit=is_joined and booking_open,
            confirmed_at=basket.confirmed_at if basket else None,
            finalized_at=basket.finalized_at if basket else None,
            message=message or _explain(drop, booking_open, is_joined, basket, bool(lines), estimate),
        )


# Turns a menu row into its API answer.
def _menu_item_response(item: CampusDropMenuItem) -> MenuItemResponse:
    return MenuItemResponse(
        id=item.id, campus_drop_id=item.campus_drop_id, name=item.name, description=item.description,
        price_paise=item.price_paise, is_veg=item.is_veg, is_available=item.is_available,
        data_source=item.data_source,  # type: ignore[arg-type]
        provider_item_id=item.provider_item_id,
    )


# Explains in plain English what the student's basket state means.
def _explain(
    drop: CampusDrop, booking_open: bool, is_joined: bool, basket: CampusDropBasket | None,
    has_lines: bool, estimate: str,
) -> str:
    if drop.status == "cancelled":
        return "This Campus Drop was cancelled, so no simulated bill applies."
    if estimate == "finalized":
        return "Finalized simulated bill (frozen at finalization). It is not a Swiggy order and nothing is paid."
    if estimate == "provisional":
        return ("Confirmed. This is a provisional estimate: your delivery share can change while other students "
                "confirm, edit or leave, until an operator finalizes the drop.")
    if not is_joined:
        if basket is not None:
            return "You are not in this drop, so your basket is not counted in the delivery split."
        return "Join this Campus Drop to create a simulated basket."
    if not booking_open:
        return "Booking is closed. This basket was not confirmed in time, so it is not counted and gets no simulated bill."
    if basket is None or not has_lines:
        return "Your basket is empty. Add dishes from this drop's menu, then confirm."
    return "Draft basket: confirm it to be counted in the delivery split. Drafts never get a simulated bill."
