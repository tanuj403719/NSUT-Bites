"""Email-verified registration (Task 09B): start -> email a code -> verify -> create the account.

Rules this service guarantees:
  * No User row exists until a correct, unexpired code is verified. Delivery failures never create accounts.
  * Codes are six digits from `secrets`, stored only as keyed HMAC digests bound to the challenge and email.
  * A pending sign-up row is locked (SELECT ... FOR UPDATE) while it is checked, so two simultaneous verifies
    cannot both succeed and simultaneous wrong guesses cannot exceed OTP_MAX_ATTEMPTS.
  * Per-email and per-IP limits are counted in the database under advisory locks, so restarts, resends,
    new challenges and concurrent requests cannot reset or slip past them.
  * The code is never returned, logged or put in an error message.
  * An email that already has an account gets the same answer as a new one (no account enumeration); that
    inbox receives a "you already have an account" note instead of a code.
"""

import logging
import math
from datetime import datetime, timedelta, timezone

from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.otp import digest_otp, generate_otp, new_challenge_id, otp_matches, rate_key_digest
from app.core.security import create_access_token, hash_password
from app.exceptions.auth_exceptions import CampusInactiveError, CampusNotFoundError, EmailAlreadyRegisteredError
from app.exceptions.registration_exceptions import (
    ChallengeNotFoundError,
    IncorrectOtpError,
    OtpExpiredError,
    OtpRateLimitedError,
    RegistrationUnavailableError,
    ResendCooldownError,
    TooManyOtpAttemptsError,
)
from app.integrations.email.base import EmailDeliveryError, EmailSender, OutgoingEmail
from app.models.auth_rate_event import OTP_SEND, OTP_VERIFY_FAIL
from app.models.pending_registration import PendingRegistration
from app.models.user import User
from app.repositories.auth_rate_event_repository import AuthRateEventRepository
from app.repositories.campus_repository import CampusRepository
from app.repositories.pending_registration_repository import PendingRegistrationRepository
from app.repositories.user_repository import UserRepository
from app.schemas.auth_schema import (
    RegisterChallengeResponse,
    RegisterRequest,
    RegisterVerifyResponse,
    normalize_email,
)
from app.schemas.user_schema import UserResponse

logger = logging.getLogger("uvicorn.error")


# Returns the current time in UTC (a function, so tests can move the clock).
def _utc_now() -> datetime:
    return datetime.now(timezone.utc)


# Whole seconds from now until a moment (never below zero).
def _seconds_until(moment: datetime, now: datetime) -> int:
    return max(0, math.ceil((moment - now).total_seconds()))


# Builds the email that carries the code. The code appears ONLY in this email.
def _code_email(to: str, otp: str) -> OutgoingEmail:
    minutes = settings.OTP_EXPIRY_MINUTES
    text = (
        f"Your NSUT Bites verification code is {otp}.\n\n"
        f"It expires in {minutes} minutes and works only for the sign-up you just started.\n"
        "Never share this code. NSUT Bites staff will never ask for it.\n\n"
        "If you didn't try to create an NSUT Bites account, you can ignore this email."
    )
    return OutgoingEmail(to=to, subject="Your NSUT Bites verification code", text=text)


# Builds the note sent instead of a code when the email already has an account (no enumeration in the API).
def _existing_account_email(to: str) -> OutgoingEmail:
    text = (
        "Someone (hopefully you) tried to create an NSUT Bites account with this email address, "
        "but an account already exists for it.\n\n"
        "If it was you, just log in. If it wasn't, you can ignore this email: nothing was changed."
    )
    return OutgoingEmail(to=to, subject="NSUT Bites sign-up attempt", text=text)


# Business logic for the three registration steps, for one request from one client IP.
class RegistrationService:
    # Needs the database session, the email sender (SMTP, or a fake in tests) and the caller's IP address.
    def __init__(self, db: Session, email_sender: EmailSender, client_ip: str) -> None:
        self.db = db
        self.sender = email_sender
        self.client_ip = client_ip or "unknown"
        self.pending = PendingRegistrationRepository(db)
        self.events = AuthRateEventRepository(db)
        self.users = UserRepository(db)
        self.campuses = CampusRepository(db)

    # ---------- shared helpers ----------

    # Returns the OTP secret, or refuses when email verification is not set up (nothing is written then).
    def _secret(self, needs_sender: bool) -> str:
        if settings.EMAIL_OTP_SECRET is None or (needs_sender and not self.sender.is_configured):
            raise RegistrationUnavailableError()
        return settings.EMAIL_OTP_SECRET.get_secret_value()

    # Refuses with the wait time when an action already reached its limit for this key in the window.
    # Must be called while the key's advisory lock is held (see AuthRateEventRepository.lock_keys).
    def _enforce_limit(self, action: str, key_digest: str, limit: int, now: datetime) -> None:
        window_start = now - timedelta(minutes=settings.OTP_RATE_WINDOW_MINUTES)
        if self.events.count_since(action, key_digest, window_start) < limit:
            return
        oldest = self.events.oldest_since(action, key_digest, window_start) or now
        wait = _seconds_until(oldest + timedelta(minutes=settings.OTP_RATE_WINDOW_MINUTES), now)
        self.db.rollback()  # releases every lock this request holds
        raise OtpRateLimitedError(max(1, wait))

    # Locks and checks the per-email and per-IP send limits, then records this send for both.
    def _count_send(self, secret: str, email: str, now: datetime) -> None:
        email_key = rate_key_digest(secret, "email", email)
        ip_key = rate_key_digest(secret, "ip", self.client_ip)
        self.events.lock_keys([(OTP_SEND, email_key), (OTP_SEND, ip_key)])
        self._enforce_limit(OTP_SEND, email_key, settings.OTP_SENDS_PER_EMAIL_PER_WINDOW, now)
        self._enforce_limit(OTP_SEND, ip_key, settings.OTP_SENDS_PER_IP_PER_WINDOW, now)
        self.events.add(OTP_SEND, email_key, now)
        self.events.add(OTP_SEND, ip_key, now)

    # Sends either the code or, for an email that already has an account, the "you already have an account"
    # note. Raises EmailDeliveryError if the email could not be delivered.
    def _deliver(self, email: str, otp: str) -> None:
        if self.users.get_by_email(email) is not None:
            self.sender.send(_existing_account_email(email))
        else:
            self.sender.send(_code_email(email, otp))

    # Builds the answer for start and resend (no code in it).
    def _challenge_response(self, pending: PendingRegistration, now: datetime) -> RegisterChallengeResponse:
        resend_at = pending.last_sent_at + timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
        return RegisterChallengeResponse(
            challenge_id=pending.challenge_id,
            email=pending.email,
            expires_in=_seconds_until(pending.expires_at, now),
            resend_available_in=_seconds_until(resend_at, now),
            resends_left=max(0, settings.OTP_MAX_SENDS_PER_CHALLENGE - pending.send_count),
        )

    # True when a pending sign-up is older than its allowed lifetime (it is then treated as gone).
    @staticmethod
    def _too_old(pending: PendingRegistration, now: datetime) -> bool:
        return pending.created_at < now - timedelta(minutes=settings.OTP_CHALLENGE_LIFETIME_MINUTES)

    # Safe cleanup of expired challenges and old abuse-limit events. Deletes nothing else (never users).
    def cleanup_expired(self, now: datetime | None = None) -> tuple[int, int]:
        now = now or _utc_now()
        challenges = self.pending.delete_created_before(now - timedelta(minutes=settings.OTP_CHALLENGE_LIFETIME_MINUTES))
        events = self.events.delete_before(now - timedelta(minutes=settings.OTP_RATE_WINDOW_MINUTES))
        self.db.commit()
        return challenges, events

    # ---------- step 1: start ----------

    # Validates the details, stores a pending sign-up with a code digest, and emails the code.
    # No user is created and no token is issued. If the email cannot be sent, the pending sign-up is removed.
    def start(self, data: RegisterRequest) -> RegisterChallengeResponse:
        secret = self._secret(needs_sender=True)
        email = normalize_email(data.email)
        campus = self.campuses.get_by_slug(data.campus_slug)
        if campus is None:
            raise CampusNotFoundError()
        if not campus.is_active:
            raise CampusInactiveError()
        password_hash = hash_password(data.password)  # slow on purpose (Argon2): done before any lock is taken

        self.cleanup_expired()
        now = _utc_now()
        self._count_send(secret, email, now)
        otp = generate_otp()
        challenge_id = new_challenge_id()
        pending = self.pending.create(PendingRegistration(
            challenge_id=challenge_id,
            full_name=data.full_name,
            email=email,
            password_hash=password_hash,
            campus_id=campus.id,
            otp_digest=digest_otp(secret, challenge_id, email, otp),
            expires_at=now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES),
            failed_attempts=0,
            send_count=1,
            last_sent_at=now,
            created_at=now,
        ))
        response = self._challenge_response(pending, now)
        self.db.commit()  # saved (and locks released) BEFORE the slow email; the counted send stays counted

        try:
            self._deliver(email, otp)
        except EmailDeliveryError:
            self.pending.delete_by_challenge(challenge_id)  # never leave a sign-up whose code nobody received
            self.db.commit()
            raise
        return response

    # ---------- resend ----------

    # Replaces the code of one pending sign-up and emails the new one. The old code stops working at once.
    # Wrong-code counts are NOT reset, and every send still counts towards the per-email and per-IP limits.
    def resend(self, challenge_id: str) -> RegisterChallengeResponse:
        secret = self._secret(needs_sender=True)
        now = _utc_now()
        pending = self.pending.get_for_update(challenge_id)  # locked: two resends cannot both pass the cooldown
        if pending is None or self._too_old(pending, now):
            if pending is not None:
                self.pending.delete_by_challenge(challenge_id)
            self.db.commit()
            raise ChallengeNotFoundError()
        if pending.failed_attempts >= settings.OTP_MAX_ATTEMPTS:
            self.db.rollback()
            raise TooManyOtpAttemptsError()
        resend_at = pending.last_sent_at + timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
        if now < resend_at:
            self.db.rollback()
            raise ResendCooldownError(max(1, _seconds_until(resend_at, now)))
        if pending.send_count >= settings.OTP_MAX_SENDS_PER_CHALLENGE:
            self.db.rollback()
            raise OtpRateLimitedError(None)  # this sign-up used all its codes: start again (limits still apply)

        email = pending.email
        self._count_send(secret, email, now)
        otp = generate_otp()
        pending.otp_digest = digest_otp(secret, pending.challenge_id, email, otp)  # the previous code is now invalid
        pending.expires_at = now + timedelta(minutes=settings.OTP_EXPIRY_MINUTES)
        pending.last_sent_at = now
        pending.send_count += 1
        self.db.flush()
        response = self._challenge_response(pending, now)
        self.db.commit()
        self._deliver(email, otp)  # on failure the student can resend after the cooldown
        return response

    # ---------- step 2: verify ----------

    # Checks a code and, if it is right, creates the verified student account and consumes the challenge.
    # Everything happens under the pending row's lock, so a code can be used once and limits hold under load.
    def verify(self, challenge_id: str, otp: str) -> RegisterVerifyResponse:
        secret = self._secret(needs_sender=False)
        now = _utc_now()
        ip_key = rate_key_digest(secret, "ip", self.client_ip)

        pending = self.pending.get_for_update(challenge_id)
        if pending is None or self._too_old(pending, now):
            if pending is not None:
                self.pending.delete_by_challenge(challenge_id)
            # A guess at an unknown challenge still counts against this IP's limit.
            self.events.lock_keys([(OTP_VERIFY_FAIL, ip_key)])
            self._enforce_limit(OTP_VERIFY_FAIL, ip_key, settings.OTP_FAILED_VERIFIES_PER_IP_PER_WINDOW, now)
            self.events.add(OTP_VERIFY_FAIL, ip_key, now)
            self.db.commit()
            raise ChallengeNotFoundError()

        email = pending.email
        email_key = rate_key_digest(secret, "email", email)
        self.events.lock_keys([(OTP_VERIFY_FAIL, email_key), (OTP_VERIFY_FAIL, ip_key)])
        self._enforce_limit(OTP_VERIFY_FAIL, email_key, settings.OTP_FAILED_VERIFIES_PER_EMAIL_PER_WINDOW, now)
        self._enforce_limit(OTP_VERIFY_FAIL, ip_key, settings.OTP_FAILED_VERIFIES_PER_IP_PER_WINDOW, now)
        if pending.failed_attempts >= settings.OTP_MAX_ATTEMPTS:
            self.db.rollback()
            raise TooManyOtpAttemptsError()
        if now >= pending.expires_at:
            self.db.rollback()
            raise OtpExpiredError()
        if not otp_matches(secret, pending.challenge_id, email, otp, pending.otp_digest):
            pending.failed_attempts += 1
            self.events.add(OTP_VERIFY_FAIL, email_key, now)
            self.events.add(OTP_VERIFY_FAIL, ip_key, now)
            attempts_left = max(0, settings.OTP_MAX_ATTEMPTS - pending.failed_attempts)
            self.db.commit()
            if attempts_left == 0:
                raise TooManyOtpAttemptsError()
            raise IncorrectOtpError(attempts_left)

        return self._create_verified_user(pending)

    # Creates the account from a verified pending sign-up and deletes every pending sign-up for that email,
    # in ONE transaction. A duplicate email (another sign-up won the race) creates nothing.
    def _create_verified_user(self, pending: PendingRegistration) -> RegisterVerifyResponse:
        email = pending.email
        campus = self.campuses.get_by_id(pending.campus_id)
        if campus is None or not campus.is_active:
            self.pending.delete_by_challenge(pending.challenge_id)
            self.db.commit()
            raise CampusInactiveError()
        if self.users.get_by_email(email) is not None:
            self.pending.delete_for_email(email)
            self.db.commit()
            raise EmailAlreadyRegisteredError()

        # Role and flags are set here by trusted code. Email ownership is proven; campus membership is NOT.
        user = User(
            campus_id=campus.id,
            full_name=pending.full_name,
            email=email,
            password_hash=pending.password_hash,
            role="student",
            is_email_verified=True,
            is_campus_verified=False,
            is_active=True,
        )
        try:
            self.users.create(user)
            self.pending.delete_for_email(email)  # consumes this challenge (and any other one for this email)
            self.db.commit()
        except IntegrityError:
            self.db.rollback()  # the unique email index won a race: nothing was created by this request
            self.pending.delete_for_email(email)
            self.db.commit()
            raise EmailAlreadyRegisteredError() from None

        self.db.refresh(user)
        return RegisterVerifyResponse(
            access_token=create_access_token(user.id),
            token_type="bearer",
            expires_in=settings.JWT_ACCESS_TOKEN_EXPIRE_MINUTES * 60,
            user=UserResponse.model_validate(user),
        )
