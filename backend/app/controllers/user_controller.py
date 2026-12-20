from app.models.user import User
from app.schemas.user_schema import UserResponse


# Turns the already-authenticated user into the safe response format.
def get_me(current_user: User) -> UserResponse:
    return UserResponse.model_validate(current_user)
