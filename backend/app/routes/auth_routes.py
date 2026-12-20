from fastapi import APIRouter, Depends, status
from sqlalchemy.orm import Session

from app.controllers import auth_controller
from app.core.database import get_db
from app.schemas.auth_schema import LoginRequest, RegisterRequest, TokenResponse
from app.schemas.user_schema import UserResponse

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


# POST /api/v1/auth/register: creates a student account.
@router.post("/register", response_model=UserResponse, status_code=status.HTTP_201_CREATED)
def register(data: RegisterRequest, db: Session = Depends(get_db)) -> UserResponse:
    return auth_controller.register(data, db)


# POST /api/v1/auth/login: returns a JWT access token.
@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return auth_controller.login(data, db)
