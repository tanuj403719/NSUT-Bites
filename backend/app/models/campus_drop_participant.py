import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, Index, String, UniqueConstraint, func, text
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


# One student's place in one Campus Drop. It records ORDERING INTENT only, not a paid order.
# There is at most one row per student per drop: leaving marks it "left", rejoining sets it back to "joined".
class CampusDropParticipant(Base):
    __tablename__ = "campus_drop_participants"

    __table_args__ = (
        UniqueConstraint("campus_drop_id", "user_id", name="uq_campus_drop_participants_drop_user"),
        CheckConstraint("status IN ('joined', 'left')", name="ck_campus_drop_participants_status"),
        # A "left" row always has left_at; a "joined" row never has it.
        CheckConstraint("(status = 'left') = (left_at IS NOT NULL)", name="ck_campus_drop_participants_left_at"),
        # Counting the students who are currently in a drop (only "joined" rows count).
        Index(
            "ix_campus_drop_participants_drop_joined",
            "campus_drop_id",
            postgresql_where=text("status = 'joined'"),
        ),
        # "My drops": the drops a student is currently in.
        Index("ix_campus_drop_participants_user_status", "user_id", "status"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # CASCADE: deleting a drop or a student removes the participation rows with it.
    campus_drop_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campus_drops.id", ondelete="CASCADE"))
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    status: Mapped[str] = mapped_column(String(10), default="joined", server_default="joined")
    joined_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    left_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
