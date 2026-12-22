from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from app.exceptions.auth_exceptions import (
    CampusInactiveError,
    CampusNotFoundError,
    EmailAlreadyRegisteredError,
    EmailNotVerifiedError,
    InvalidCredentialsError,
)
from app.exceptions.registration_exceptions import (
    ChallengeNotFoundError,
    IncorrectOtpError,
    OtpExpiredError,
    OtpRateLimitedError,
    RegistrationError,
    RegistrationUnavailableError,
    ResendCooldownError,
    TooManyOtpAttemptsError,
)
from app.integrations.email.base import EmailDeliveryError, EmailSender
from app.schemas.auth_schema import (
    LoginRequest,
    RegisterChallengeResponse,
    RegisterRequest,
    RegisterVerifyResponse,
    TokenResponse,
)
from app.services.auth_service import AuthService
from app.services.registration_service import RegistrationService


# Builds an HTTP error with a reason code the frontend can act on (and an optional Retry-After header).
def _error(status_code: int, code: str, message: str, retry_after: int | None = None, **extra: object) -> HTTPException:
    detail = {"code": code, "message": message, **extra}
    headers = {"Retry-After": str(retry_after)} if retry_after else None
    if retry_after:
        detail["retry_after_seconds"] = retry_after
    return HTTPException(status_code, detail, headers=headers)


# Turns a registration problem into a short, safe HTTP error. Never includes a code, password or digest.
def _registration_error_to_http(error: Exception) -> HTTPException:
    if isinstance(error, RegistrationUnavailableError):
        return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "EMAIL_VERIFICATION_UNAVAILABLE",
                      "Email verification isn't set up on this server yet, so new accounts can't be created right now.")
    if isinstance(error, EmailDeliveryError):
        return _error(status.HTTP_503_SERVICE_UNAVAILABLE, "EMAIL_DELIVERY_FAILED",
                      "We couldn't send the verification email. Check the address and try again in a minute.")
    if isinstance(error, ChallengeNotFoundError):
        return _error(status.HTTP_410_GONE, "OTP_CHALLENGE_INVALID",
                      "This sign-up has expired or was already completed. Please start again.")
    if isinstance(error, OtpExpiredError):
        return _error(status.HTTP_400_BAD_REQUEST, "OTP_EXPIRED", "This code has expired. Send a new code.")
    if isinstance(error, IncorrectOtpError):
        tries = "1 try" if error.attempts_left == 1 else f"{error.attempts_left} tries"
        return _error(status.HTTP_400_BAD_REQUEST, "OTP_INCORRECT", f"That code isn't right. {tries} left.",
                      attempts_left=error.attempts_left)
    if isinstance(error, TooManyOtpAttemptsError):
        return _error(status.HTTP_429_TOO_MANY_REQUESTS, "OTP_TOO_MANY_ATTEMPTS",
                      "Too many wrong codes for this sign-up. Please start again.")
    if isinstance(error, ResendCooldownError):
        return _error(status.HTTP_429_TOO_MANY_REQUESTS, "OTP_RESEND_COOLDOWN",
                      f"Please wait {error.retry_after_seconds} seconds before asking for a new code.",
                      retry_after=error.retry_after_seconds)
    if isinstance(error, OtpRateLimitedError):
        return _error(status.HTTP_429_TOO_MANY_REQUESTS, "OTP_RATE_LIMITED",
                      "Too many verification requests. Please wait and try again later.",
                      retry_after=error.retry_after_seconds)
    if isinstance(error, CampusNotFoundError):
        return HTTPException(status.HTTP_404_NOT_FOUND, "Campus not found")
    if isinstance(error, CampusInactiveError):
        return HTTPException(status.HTTP_400_BAD_REQUEST, "Campus is not active")
    if isinstance(error, EmailAlreadyRegisteredError):  # only reachable by someone who proved they own the inbox
        return _error(status.HTTP_409_CONFLICT, "EMAIL_ALREADY_REGISTERED", "This email already has an account. Log in instead.")
    return HTTPException(status.HTTP_400_BAD_REQUEST, "Registration failed")


# The old one-step registration. It no longer creates accounts, so it cannot skip email verification.
def register_legacy() -> None:
    raise _error(status.HTTP_410_GONE, "EMAIL_VERIFICATION_REQUIRED",
                 "Registration now needs email verification. Use POST /api/v1/auth/register/start, "
                 "then POST /api/v1/auth/register/verify with the emailed code.")


# Step 1: validates the details, stores a pending sign-up and emails a code. No account or token yet.
def register_start(data: RegisterRequest, db: Session, sender: EmailSender, client_ip: str) -> RegisterChallengeResponse:
    try:
        return RegistrationService(db, sender, client_ip).start(data)
    except (RegistrationError, EmailDeliveryError, CampusNotFoundError, CampusInactiveError) as error:
        raise _registration_error_to_http(error)


# Step 2: checks the code; on success creates the verified account and returns a normal access token.
def register_verify(challenge_id: str, otp: str, db: Session, sender: EmailSender, client_ip: str) -> RegisterVerifyResponse:
    try:
        return RegistrationService(db, sender, client_ip).verify(challenge_id, otp)
    except (RegistrationError, CampusInactiveError, EmailAlreadyRegisteredError) as error:
        raise _registration_error_to_http(error)


# Sends a replacement code (the previous one stops working).
def register_resend(challenge_id: str, db: Session, sender: EmailSender, client_ip: str) -> RegisterChallengeResponse:
    try:
        return RegistrationService(db, sender, client_ip).resend(challenge_id)
    except (RegistrationError, EmailDeliveryError) as error:
        raise _registration_error_to_http(error)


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
    except EmailNotVerifiedError:
        raise _error(status.HTTP_403_FORBIDDEN, "EMAIL_NOT_VERIFIED",
                     "This account's email isn't verified, and this server requires verified emails to log in.")
