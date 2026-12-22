import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, Integer, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


# A sign-up that is waiting for its email one-time code (OTP). No User exists until the code is verified.
# Stored: the Argon2 password hash (never the password) and a keyed HMAC digest of the code (never the code).
# The row is deleted when the code is verified (so a code can be used only once) and by the cleanup of
# challenges older than OTP_CHALLENGE_LIFETIME_MINUTES.
class PendingRegistration(Base):
    __tablename__ = "pending_registrations"

    __table_args__ = (
        CheckConstraint("failed_attempts >= 0", name="ck_pending_registrations_failed_attempts"),
        CheckConstraint("send_count >= 1", name="ck_pending_registrations_send_count"),
        # A hex SHA-256 HMAC digest is always 64 characters.
        CheckConstraint("char_length(otp_digest) = 64", name="ck_pending_registrations_otp_digest"),
        # Emails are stored normalized (trimmed, lowercase), like users.email lookups.
        CheckConstraint("email = lower(email)", name="ck_pending_registrations_email_lower"),
        CheckConstraint("expires_at > created_at", name="ck_pending_registrations_expiry"),
        # Finding (and removing) every pending sign-up for one email after a successful verification.
        Index("ix_pending_registrations_email", "email"),
        # The cleanup deletes old challenges by age.
        Index("ix_pending_registrations_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # Opaque, cryptographically random id given to the browser (secrets.token_urlsafe). Unique.
    challenge_id: Mapped[str] = mapped_column(String(64), unique=True)
    full_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254))
    password_hash: Mapped[str] = mapped_column(String(255))
    # CASCADE: if a campus is ever removed, its unfinished sign-ups go with it (no user exists yet).
    campus_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campuses.id", ondelete="CASCADE"))
    # HMAC-SHA256(EMAIL_OTP_SECRET, challenge id + email + code), as hex. Replaced on every resend.
    otp_digest: Mapped[str] = mapped_column(String(64))
    # When the CURRENT code stops working (a resend gives a new code and a new expiry).
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    # Wrong codes so far for this sign-up. Never reset, not even by a resend.
    failed_attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    # Codes sent so far (the first one plus resends).
    send_count: Mapped[int] = mapped_column(Integer, default=1, server_default="1")
    last_sent_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
