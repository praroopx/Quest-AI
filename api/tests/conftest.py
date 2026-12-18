import os

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://quest:dev@localhost:5442/app_test")
os.environ.setdefault("API_JWT_SECRET", "test-secret-test-secret-test-secret")

from app import models  # noqa: E402,F401  (registers tables)
from app.db import Base, get_db, get_engine  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture(scope="session", autouse=True)
def _schema():
    engine = get_engine()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield


@pytest.fixture
def db():
    """Each test runs inside a transaction that is rolled back afterwards."""
    conn = get_engine().connect()
    tx = conn.begin()
    session = Session(bind=conn, join_transaction_mode="create_savepoint")
    yield session
    session.close()
    tx.rollback()
    conn.close()


@pytest.fixture
def user(db):
    u = models.User(email="owner@example.com", name="Owner")
    db.add(u)
    db.flush()
    return u


@pytest.fixture
def client(db):
    app = create_app()
    app.dependency_overrides[get_db] = lambda: db
    return TestClient(app)
