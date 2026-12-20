import uuid
from datetime import datetime
from typing import TYPE_CHECKING

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    column,
    false,
    func,
    true,
)
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base

# Campus is only imported for type hints, which avoids a circular import.
if TYPE_CHECKING:
    from app.models.campus import Campus


# A person using the app. Passwords are stored only as hashes (hashing comes later).
class User(Base):
    __tablename__ = "users"

    __table_args__ = (
        # Only these three roles are allowed in the database.
        CheckConstraint(
            "role IN ('student', 'operator', 'admin')", name="ck_users_role"
        ),
        # Unique index on lower(email) so "A@x.com" and "a@x.com" count as duplicates.
        Index("uq_users_email_lower", func.lower(column("email")), unique=True),
    )

    id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), primary_key=True, default=uuid.uuid4
    )
    # RESTRICT stops a campus from being deleted while it still has users.
    campus_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("campuses.id", ondelete="RESTRICT"), index=True
    )
    full_name: Mapped[str] = mapped_column(String(100))
    email: Mapped[str] = mapped_column(String(254), unique=True)
    password_hash: Mapped[str] = mapped_column(String(255))
    role: Mapped[str] = mapped_column(
        String(20), default="student", server_default="student"
    )
    is_email_verified: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    is_campus_verified: Mapped[bool] = mapped_column(
        Boolean, default=False, server_default=false()
    )
    is_active: Mapped[bool] = mapped_column(
        Boolean, default=True, server_default=true()
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    campus: Mapped["Campus"] = relationship(back_populates="users")
