"""Who is making a Campus Drop request. Always built from the logged-in user's database record."""

import uuid
from dataclasses import dataclass

from app.exceptions.campus_drop_exceptions import OperatorRequiredError

OPERATOR_ROLES = frozenset({"operator", "admin"})
DEFAULT_CAMPUS_TIMEZONE = "Asia/Kolkata"


# The logged-in user's id, campus, role and campus time zone (never taken from the request body).
@dataclass(frozen=True)
class CampusActor:
    user_id: uuid.UUID
    campus_id: uuid.UUID
    role: str
    timezone_name: str = DEFAULT_CAMPUS_TIMEZONE

    # True for campus operators and admins (they manage pickup points and drops of THEIR campus).
    @property
    def is_operator(self) -> bool:
        return self.role in OPERATOR_ROLES


# Stops the request unless the user is an operator or admin.
def require_operator(actor: CampusActor) -> None:
    if not actor.is_operator:
        raise OperatorRequiredError()
