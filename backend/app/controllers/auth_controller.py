from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.exceptions.auth_exceptions import (
    CampusInactiveError,
    CampusNotFoundError,
    EmailAlreadyRegisteredError,
    InvalidCredentialsError,
)
from app.schemas.auth_schema import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user_schema import UserResponse
from app.services.auth_service import AuthService


# Handles a registration request: calls the service and maps errors to HTTP codes.
def register(data: RegisterRequest, db: Session) -> UserResponse:
    try:
        return AuthService(db).register_student(data)
    except CampusNotFoundError:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Campus not found")
    except CampusInactiveError:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "Campus is not active")
    except EmailAlreadyRegisteredError:
        raise HTTPException(status.HTTP_409_CONFLICT, "Email is already registered")


# Handles a login request: calls the service and answers 401 for bad credentials.
def login(data: LoginRequest, db: Session) -> TokenResponse:
    try:
        return AuthService(db).login(data)
    except InvalidCredentialsError:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Invalid email or password",
            headers={"WWW-Authenticate": "Bearer"},
        )
