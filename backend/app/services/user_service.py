import uuid

from sqlalchemy.orm import Session

from app.exceptions.auth_exceptions import InvalidTokenError
from app.models.user import User
from app.repositories.user_repository import UserRepository


# Business logic for reading users.
class UserService:
    # Stores the session and creates the user repository.
    def __init__(self, db: Session) -> None:
        self.user_repository = UserRepository(db)

    # Loads a user from the database and makes sure the account can still be used.
    def get_active_user(self, user_id: uuid.UUID) -> User:
        user = self.user_repository.get_by_id(user_id)
        if user is None or not user.is_active:
            raise InvalidTokenError("User not found or inactive")
        return user
