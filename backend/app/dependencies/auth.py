import uuid

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.database import get_db
from app.core.security import decode_access_token
from app.exceptions.auth_exceptions import InvalidTokenError
from app.models.user import User
from app.services.user_service import UserService

# auto_error=False lets us return our own 401 (and shows the Authorize button in Swagger).
bearer_scheme = HTTPBearer(auto_error=False)


# Builds the 401 error used for every failed authentication.
def _unauthorized() -> HTTPException:
    return HTTPException(
        status_code=status.HTTP_401_UNAUTHORIZED,
        detail="Could not validate credentials",
        headers={"WWW-Authenticate": "Bearer"},
    )


# Finds the logged-in user from the Bearer token, or answers 401.
def get_current_user(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> User:
    if credentials is None:
        raise _unauthorized()
    try:
        claims = decode_access_token(credentials.credentials)
        user_id = uuid.UUID(claims["sub"])
        # Role and active status come from the database, not from the token.
        return UserService(db).get_active_user(user_id)
    except (InvalidTokenError, ValueError):
        raise _unauthorized()
