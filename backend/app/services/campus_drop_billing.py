"""Simulated billing steps shared by the Campus Drop service (finalize, leave) and the basket service.

These functions change rows inside the CALLER's transaction and never commit: the caller already holds the
drop's row lock (SELECT ... FOR UPDATE) and commits everything together, so a basket can never change while
its drop is being finalized. Nothing here talks to Swiggy, places an order or takes a payment.
"""

import uuid
from datetime import datetime

from app.models.campus_drop import CampusDrop
from app.repositories.campus_drop_basket_repository import CampusDropBasketRepository
from app.services.delivery_cost import split_delivery_fee


# Freezes the simulated bill of every eligible basket of a drop that is being locked, and returns how many
# baskets were billed. Eligible = confirmed, at least one line, owner still joined. Each gets:
# - its food subtotal, recalculated from the saved price snapshots;
# - an equal share of the drop's hypothetical delivery fee (leftover paise go one each to the earliest
#   confirmed baskets, so the shares add up to exactly the fee);
# - its estimated total (subtotal + share), and status "finalized".
# Draft or empty baskets are left as they are and get no bill. The count is saved on the drop.
def freeze_eligible_baskets(baskets: CampusDropBasketRepository, drop: CampusDrop, now: datetime) -> int:
    eligible = baskets.eligible_for_drop(drop.id)
    subtotals = baskets.subtotals_of([basket.id for basket in eligible])
    shares = split_delivery_fee(drop.estimated_delivery_fee_paise, len(eligible))
    for basket, share in zip(eligible, shares, strict=True):
        basket.food_subtotal_paise = subtotals[basket.id]
        basket.delivery_share_paise = share
        basket.estimated_total_paise = basket.food_subtotal_paise + share
        basket.status = "finalized"
        basket.finalized_at = now
    drop.finalized_basket_count = len(eligible)
    return len(eligible)


# When a student leaves a drop, their confirmed basket goes back to draft, so it is no longer counted in
# the delivery split (if they rejoin, they must confirm again). The basket's lines are kept.
def unconfirm_basket_after_leave(baskets: CampusDropBasketRepository, participant_id: uuid.UUID) -> None:
    basket = baskets.get_for_participant(participant_id)
    if basket is not None and basket.status == "confirmed":
        basket.status = "draft"
        basket.confirmed_at = None
