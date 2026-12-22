from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.dependencies.order import build_order_adapter
from app.integrations.swiggy.order_refs import order_reference_store
from app.models.user import User
from app.repositories.campus_find_repository import CampusFindRepository
from app.repositories.campus_find_vote_repository import CampusFindVoteRepository
from app.services.campus_find_service import CampusFindService
from app.services.campus_find_vote_service import CampusFindVoteService
from app.services.repeat_purchase_service import RepeatPurchaseService


# Builds the Repeat-3 checker for the logged-in student, using their own Swiggy connection (or mock mode).
def get_repeat_purchase_service(current_user: User = Depends(get_current_user)) -> RepeatPurchaseService:
    adapter, connection_lookup = build_order_adapter(current_user.id)
    return RepeatPurchaseService(
        adapter,
        current_user.id,
        connection_lookup,
        order_reference_store,
        settings.PURCHASE_FINGERPRINT_SECRET,
        settings.CAMPUS_FIND_MAX_DETAIL_LOOKUPS,
    )


# Builds the Campus Finds service. User id and campus come from the logged-in user's database record.
def get_campus_find_service(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    repeat_service: RepeatPurchaseService = Depends(get_repeat_purchase_service),
) -> CampusFindService:
    return CampusFindService(
        CampusFindRepository(db), repeat_service, current_user.id, current_user.campus_id, CampusFindVoteRepository(db)
    )


# Builds the helpful-vote service. It never talks to Swiggy, so it needs no Swiggy connection.
# User id and campus come from the logged-in user's database record, never from the request.
def get_campus_find_vote_service(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> CampusFindVoteService:
    return CampusFindVoteService(
        CampusFindRepository(db), CampusFindVoteRepository(db), current_user.id, current_user.campus_id
    )
