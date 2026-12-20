import uuid
from collections.abc import Generator

import pytest
from sqlalchemy.orm import Session

from fastapi.testclient import TestClient

from app.core.database import engine, get_db
from app.main import app
from app.models import Campus


# Gives each test a session inside a transaction that is always rolled back,
# so no test data is ever saved in the database.
@pytest.fixture()
def db_session() -> Generator[Session, None, None]:
    connection = engine.connect()
    outer_transaction = connection.begin()
    # create_savepoint lets session.rollback() undo one failed statement only.
    session = Session(bind=connection, join_transaction_mode="create_savepoint")
    try:
        yield session
    finally:
        session.close()
        outer_transaction.rollback()
        connection.close()


# Creates a temporary campus (rolled back after the test).
@pytest.fixture()
def campus(db_session: Session) -> Campus:
    new_campus = Campus(
        name="Test Campus", slug=f"test-{uuid.uuid4().hex[:8]}", city="Delhi"
    )
    db_session.add(new_campus)
    db_session.flush()
    return new_campus


# A test web client whose database session is the rolled-back test session.
# Service commits only release a savepoint, so nothing escapes the test.
@pytest.fixture()
def client(db_session: Session) -> Generator[TestClient, None, None]:
    app.dependency_overrides[get_db] = lambda: db_session
    yield TestClient(app)
    app.dependency_overrides.clear()
