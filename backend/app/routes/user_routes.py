from fastapi import APIRouter, Depends

from app.controllers import user_controller
from app.dependencies.auth import get_current_user
from app.models.user import User
from app.schemas.user_schema import UserResponse

router = APIRouter(prefix="/api/v1/users", tags=["users"])


# GET /api/v1/users/me: returns the profile of the logged-in user.
@router.get("/me", response_model=UserResponse)
def read_me(current_user: User = Depends(get_current_user)) -> UserResponse:
    return user_controller.get_me(current_user)
