import os
from types import SimpleNamespace
from datetime import datetime, timedelta, timezone

import jwt

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://quest:dev@localhost:5442/app_test")
os.environ.setdefault("API_JWT_SECRET", "test-secret-test-secret-test-secret")
os.environ["LLM_MODEL"] = "test-model"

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


def make_token(email, *, secret=None, exp_delta=timedelta(minutes=5), name=None):
    claims = {"email": email, "name": name, "exp": datetime.now(timezone.utc) + exp_delta}
    return jwt.encode(claims, secret or os.environ["API_JWT_SECRET"], algorithm="HS256")


@pytest.fixture
def auth_a():
    return {"Authorization": f"Bearer {make_token('a@example.com')}"}


@pytest.fixture
def auth_b():
    return {"Authorization": f"Bearer {make_token('b@example.com')}"}


class FakeClient:
    """Stands in for openai.OpenAI (pointed at OpenRouter): returns queued results as message content."""

    def __init__(self, results=None):
        self.results = list(results or [])
        self.calls = []
        self.chat = SimpleNamespace(completions=SimpleNamespace(create=self._create))

    def queue(self, result):
        self.results.append(result)

    def _create(self, **kw):
        self.calls.append(kw)
        r = self.results.pop(0)
        if isinstance(r, Exception):
            raise r
        content = r if r is None or isinstance(r, str) else r.model_dump_json()
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


@pytest.fixture
def fake_llm(client):
    from app.workflows.generator import get_llm_client

    fake = FakeClient()
    client.app.dependency_overrides[get_llm_client] = lambda: fake
    return fake
