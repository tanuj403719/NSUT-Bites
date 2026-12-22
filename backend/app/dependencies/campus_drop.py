from fastapi import Depends
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.repositories.campus_drop_basket_repository import CampusDropBasketRepository
from app.repositories.campus_drop_menu_repository import CampusDropMenuRepository
from app.repositories.campus_drop_participant_repository import CampusDropParticipantRepository
from app.repositories.campus_drop_repository import CampusDropRepository
from app.repositories.campus_pickup_point_repository import CampusPickupPointRepository
from app.services.campus_actor import CampusActor
from app.services.campus_drop_basket_service import CampusDropBasketService
from app.services.campus_drop_service import CampusDropService
from app.services.campus_pickup_point_service import CampusPickupPointService


# Describes the logged-in user for Campus Drops: id, campus, role and campus time zone, all from the database.
def get_campus_actor(current_user: User = Depends(get_current_user)) -> CampusActor:
    return CampusActor(
        user_id=current_user.id,
        campus_id=current_user.campus_id,
        role=current_user.role,
        timezone_name=current_user.campus.timezone,
    )


# Builds the pickup point service for the logged-in user.
def get_pickup_point_service(
    actor: CampusActor = Depends(get_campus_actor), db: Session = Depends(get_db)
) -> CampusPickupPointService:
    return CampusPickupPointService(CampusPickupPointRepository(db), actor)


# Builds the Campus Drop service for the logged-in user. It never talks to Swiggy.
def get_campus_drop_service(
    actor: CampusActor = Depends(get_campus_actor), db: Session = Depends(get_db)
) -> CampusDropService:
    return CampusDropService(
        CampusDropRepository(db), CampusDropParticipantRepository(db), CampusPickupPointRepository(db), actor,
        CampusDropBasketRepository(db),
    )


# Builds the simulated menu and basket service for the logged-in user. It never talks to Swiggy.
def get_campus_drop_basket_service(
    actor: CampusActor = Depends(get_campus_actor), db: Session = Depends(get_db)
) -> CampusDropBasketService:
    return CampusDropBasketService(
        CampusDropRepository(db), CampusDropParticipantRepository(db), CampusDropMenuRepository(db),
        CampusDropBasketRepository(db), actor,
    )
