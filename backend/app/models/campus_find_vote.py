import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Index, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import Base


# One "helpful" vote from one student on one published Campus Find.
# The unique constraint means a student can vote at most once per review, even with simultaneous requests.
# Votes live only inside NSUT Bites: they never change anything on Swiggy.
class CampusFindVote(Base):
    __tablename__ = "campus_find_votes"

    __table_args__ = (
        # One vote per student per review. Its index (review first) also serves "count the votes of a review"
        # and "has this student voted on this review?".
        UniqueConstraint("campus_find_id", "user_id", name="uq_campus_find_votes_find_user"),
        # Counting a review's votes from the last 7 days (trending) without reading the table rows.
        Index("ix_campus_find_votes_find_created", "campus_find_id", "created_at"),
        # A student's own votes, newest first (also makes deleting a user's votes fast).
        Index("ix_campus_find_votes_user_created", "user_id", "created_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    # CASCADE: deleting a review deletes its votes.
    campus_find_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("campus_finds.id", ondelete="CASCADE"))
    # CASCADE: deleting a student deletes their votes.
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
