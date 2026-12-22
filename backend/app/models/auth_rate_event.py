import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, Index, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base

# The two counted actions: a code was sent, or a wrong code was entered.
OTP_SEND = "otp_send"
OTP_VERIFY_FAIL = "otp_verify_fail"


# One counted sign-up action, used for abuse limits per email and per client IP over a sliding window.
# key_digest is a keyed HMAC of "email:<address>" or "ip:<address>", so no raw IP address is stored here.
# Rows are kept in the database (not memory) so restarts, resends and new challenges cannot reset the limits.
class AuthRateEvent(Base):
    __tablename__ = "auth_rate_events"

    __table_args__ = (
        CheckConstraint("action IN ('otp_send', 'otp_verify_fail')", name="ck_auth_rate_events_action"),
        CheckConstraint("char_length(key_digest) = 64", name="ck_auth_rate_events_key_digest"),
        # "How many sends for this key since time T?" without reading the table.
        Index("ix_auth_rate_events_lookup", "action", "key_digest", "created_at"),
        # The cleanup deletes old events by age.
        Index("ix_auth_rate_events_created_at", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    action: Mapped[str] = mapped_column(String(20))
    key_digest: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
