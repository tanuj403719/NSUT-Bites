# Importing the models here registers them on Base.metadata (needed by Alembic).
from app.models.campus import Campus
from app.models.user import User

__all__ = ["Campus", "User"]
