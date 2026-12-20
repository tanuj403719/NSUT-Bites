import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.user import User


# Database queries for the users table. No business rules live here.
class UserRepository:
    # Stores the database session used for all queries.
    def __init__(self, db: Session) -> None:
        self.db = db

    # Finds a user by id, or returns None.
    def get_by_id(self, user_id: uuid.UUID) -> User | None:
        return self.db.get(User, user_id)

    # Finds a user by email, ignoring upper/lower case, or returns None.
    def get_by_email(self, email: str) -> User | None:
        return self.db.scalar(select(User).where(func.lower(User.email) == email.lower()))

    # Adds a new user and flushes it so the database checks constraints (the caller commits).
    def create(self, user: User) -> User:
        self.db.add(user)
        self.db.flush()
        return user
