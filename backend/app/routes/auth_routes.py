from fastapi import APIRouter, Depends, Request, status
from sqlalchemy.orm import Session

from app.controllers import auth_controller
from app.core.database import get_db
from app.dependencies.email import get_email_sender
from app.integrations.email.base import EmailSender
from app.schemas.auth_schema import (
    LoginRequest,
    RegisterChallengeResponse,
    RegisterRequest,
    RegisterResendRequest,
    RegisterVerifyRequest,
    RegisterVerifyResponse,
    TokenResponse,
)

router = APIRouter(prefix="/api/v1/auth", tags=["auth"])


# The caller's IP address as seen by this server (used only for abuse limits, stored only as an HMAC).
# X-Forwarded-For is NOT trusted, because any client could fake it.
def _client_ip(request: Request) -> str:
    return request.client.host if request.client else "unknown"


# POST /api/v1/auth/register: retired. It never creates an account (answers 410 with the new steps).
@router.post("/register", status_code=status.HTTP_410_GONE, deprecated=True)
def register() -> None:
    auth_controller.register_legacy()


# POST /api/v1/auth/register/start: checks the details and emails a six-digit code. No account is created yet.
@router.post("/register/start", response_model=RegisterChallengeResponse, status_code=status.HTTP_202_ACCEPTED)
def register_start(
    data: RegisterRequest,
    request: Request,
    db: Session = Depends(get_db),
    sender: EmailSender = Depends(get_email_sender),
) -> RegisterChallengeResponse:
    return auth_controller.register_start(data, db, sender, _client_ip(request))


# POST /api/v1/auth/register/verify: checks the code, creates the verified account and returns an access token.
@router.post("/register/verify", response_model=RegisterVerifyResponse, status_code=status.HTTP_201_CREATED)
def register_verify(
    data: RegisterVerifyRequest,
    request: Request,
    db: Session = Depends(get_db),
    sender: EmailSender = Depends(get_email_sender),
) -> RegisterVerifyResponse:
    return auth_controller.register_verify(data.challenge_id, data.otp, db, sender, _client_ip(request))


# POST /api/v1/auth/register/resend: emails a new code (after the cooldown); the previous code stops working.
@router.post("/register/resend", response_model=RegisterChallengeResponse)
def register_resend(
    data: RegisterResendRequest,
    request: Request,
    db: Session = Depends(get_db),
    sender: EmailSender = Depends(get_email_sender),
) -> RegisterChallengeResponse:
    return auth_controller.register_resend(data.challenge_id, db, sender, _client_ip(request))


# POST /api/v1/auth/login: returns a JWT access token.
@router.post("/login", response_model=TokenResponse)
def login(data: LoginRequest, db: Session = Depends(get_db)) -> TokenResponse:
    return auth_controller.login(data, db)
