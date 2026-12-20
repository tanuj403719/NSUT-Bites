import uuid

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.models import Campus, User


# Builds a test user; extra keyword arguments override the defaults.
def make_user(campus: Campus, **overrides) -> User:
    values = {
        "campus_id": campus.id,
        "full_name": "Test Student",
        "email": f"{uuid.uuid4().hex[:8]}@example.com",
        "password_hash": "not-a-real-hash",
    }
    values.update(overrides)
    return User(**values)


# A campus is saved with its default values filled in.
def test_create_campus_with_defaults(db_session: Session, campus: Campus) -> None:
    assert isinstance(campus.id, uuid.UUID)
    assert campus.timezone == "Asia/Kolkata"
    assert campus.is_active is True
    assert campus.created_at is not None
    assert campus.updated_at is not None


# A user belongs to a campus and the relationship works both ways.
def test_user_campus_relationship(db_session: Session, campus: Campus) -> None:
    user = make_user(campus)
    db_session.add(user)
    db_session.flush()
    db_session.refresh(campus)
    assert user.campus is campus
    assert user in campus.users


# Verification flags are false, role is student and active is true by default.
def test_user_defaults(db_session: Session, campus: Campus) -> None:
    user = make_user(campus)
    db_session.add(user)
    db_session.flush()
    assert user.is_email_verified is False
    assert user.is_campus_verified is False
    assert user.is_active is True
    assert user.role == "student"


# The same email twice is rejected.
def test_duplicate_email_rejected(db_session: Session, campus: Campus) -> None:
    db_session.add(make_user(campus, email="dup@example.com"))
    db_session.flush()
    db_session.add(make_user(campus, email="dup@example.com"))
    with pytest.raises(IntegrityError):
        db_session.flush()


# The same email with different letter case is also rejected.
def test_duplicate_email_different_case_rejected(
    db_session: Session, campus: Campus
) -> None:
    db_session.add(make_user(campus, email="Case@Example.com"))
    db_session.flush()
    db_session.add(make_user(campus, email="case@example.com"))
    with pytest.raises(IntegrityError):
        db_session.flush()


# A role outside student/operator/admin is rejected.
def test_invalid_role_rejected(db_session: Session, campus: Campus) -> None:
    db_session.add(make_user(campus, role="superuser"))
    with pytest.raises(IntegrityError):
        db_session.flush()


# A user pointing to a campus that does not exist is rejected.
def test_invalid_campus_rejected(db_session: Session, campus: Campus) -> None:
    db_session.add(make_user(campus, campus_id=uuid.uuid4()))
    with pytest.raises(IntegrityError):
        db_session.flush()


# A campus that still has users cannot be deleted.
def test_campus_with_users_cannot_be_deleted(
    db_session: Session, campus: Campus
) -> None:
    db_session.add(make_user(campus))
    db_session.flush()
    db_session.expunge_all()
    campus_row = db_session.get(Campus, campus.id)
    # Remove only the campus row, ignoring the ORM relationship handling.
    with pytest.raises(IntegrityError):
        db_session.execute(
            Campus.__table__.delete().where(Campus.id == campus_row.id)
        )


# Required fields cannot be left empty.
@pytest.mark.parametrize(
    "field", ["full_name", "email", "password_hash", "campus_id"]
)
def test_user_required_fields(db_session: Session, campus: Campus, field: str) -> None:
    db_session.add(make_user(campus, **{field: None}))
    with pytest.raises(IntegrityError):
        db_session.flush()


# Required campus fields cannot be left empty.
@pytest.mark.parametrize("field", ["name", "slug", "city"])
def test_campus_required_fields(db_session: Session, field: str) -> None:
    values = {"name": "X", "slug": f"s-{uuid.uuid4().hex[:6]}", "city": "Delhi"}
    values[field] = None
    db_session.add(Campus(**values))
    with pytest.raises(IntegrityError):
        db_session.flush()


# Two campuses cannot share a slug.
def test_duplicate_campus_slug_rejected(db_session: Session, campus: Campus) -> None:
    db_session.add(Campus(name="Other", slug=campus.slug, city="Delhi"))
    with pytest.raises(IntegrityError):
        db_session.flush()
