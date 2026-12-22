from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.security import create_access_token, hash_password, verify_password
from app.exceptions.auth_exceptions import (
    CampusInactiveError,
    CampusNotFoundError,
    EmailAlreadyRegisteredError,
    EmailNotVerifiedError,
    InvalidCredentialsError,
)
from app.models.user import User
from app.repositories.campus_repository import CampusRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth_schema import (
    LoginRequest,
    RegisterRequest,
    TokenResponse,
    normalize_email,
)
from app.schemas.user_schema import UserResponse

# A real Argon2 hash of a throwaway password. When a login email is unknown we still
# verify against this, so "unknown user" takes about as long as "wrong password".
DUMMY_PASSWORD_HASH = hash_password("dummy-password-for-timing-only")


# Business logic for registering and logging in students.
class AuthService:
    # Stores the session and creates the repositories this service needs.
    def __init__(self, db: Session) -> None:
        self.db = db
        self.user_repository = UserRepository(db)
        self.campus_repository = CampusRepository(db)

    # Creates a new student account and returns its safe public data.
    # Since Task 09B NO API route calls this: accounts are created only by RegistrationService after a
    # verified email code. It is kept for trusted local scripts and tests that build fixture users.
    def register_student(self, data: RegisterRequest) -> UserResponse:
        email = normalize_email(data.email)

        campus = self.campus_repository.get_by_slug(data.campus_slug)
        if campus is None:
            raise CampusNotFoundError()
        if not campus.is_active:
            raise CampusInactiveError()

        if self.user_repository.get_by_email(email) is not None:
            raise EmailAlreadyRegisteredError()

        # Role and verification flags are set here by trusted code, never by the client.
        user = User(
            campus_id=campus.id,
            full_name=data.full_name,
            email=email,
            password_hash=hash_password(data.password),
            role="student",
            is_email_verified=False,
            is_campus_verified=False,
            is_active=True,
        )

        try:
            self.user_repository.create(user)
            self.db.commit()
        except IntegrityError:
            # Two people registering the same email at once: the database unique rule wins.
            self.db.rollback()
            raise EmailAlreadyRegisteredError()

        return UserResponse.model_validate(user)

    # Checks email and password and returns an access token if they are correct.
    # Legacy accounts (made before email verification) keep logging in unless REQUIRE_VERIFIED_EMAIL_FOR_LOGIN
    # is on; they are never marked verified automatically. New accounts are always verified at creation.
    def login(self, data: LoginRequest) -> TokenResponse:
        user = self.user_repository.get_by_email(normalize_email(data.email))

        # Always do one password check, so response time does not reveal if the email exists.
        password_hash = user.password_hash if user else DUMMY_PASSWORD_HASH
        password_is_correct = verify_password(data.password, password_hash)

        if user is None or not password_is_correct or not user.is_active:
            raise InvalidCredentialsError()
        if settings.REQUIRE_VERIFIED_EMAIL_FOR_LOGIN and not user.is_email_verified:
            raise EmailNotVerifiedError()

        return TokenResponse(
            access_token=create_access_token(user.id),
            token_type="bearer",
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
        )
