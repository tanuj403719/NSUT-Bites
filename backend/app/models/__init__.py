# Importing the models here registers them on Base.metadata (needed by Alembic).
from app.models.auth_rate_event import AuthRateEvent
from app.models.campus import Campus
from app.models.campus_drop import CampusDrop
from app.models.campus_drop_basket import CampusDropBasket
from app.models.campus_drop_basket_item import CampusDropBasketItem
from app.models.campus_drop_menu_item import CampusDropMenuItem
from app.models.campus_drop_participant import CampusDropParticipant
from app.models.campus_find import CampusFind
from app.models.campus_find_vote import CampusFindVote
from app.models.campus_pickup_point import CampusPickupPoint
from app.models.pending_registration import PendingRegistration
from app.models.user import User

__all__ = [
    "AuthRateEvent",
    "Campus",
    "CampusDrop",
    "CampusDropBasket",
    "CampusDropBasketItem",
    "CampusDropMenuItem",
    "CampusDropParticipant",
    "CampusFind",
    "CampusFindVote",
    "CampusPickupPoint",
    "PendingRegistration",
    "User",
]
