import os

import pytest
from fastapi.testclient import TestClient

os.environ.setdefault("DATABASE_URL", "postgresql+psycopg://quest:dev@localhost:5442/app_test")
os.environ.setdefault("API_JWT_SECRET", "test-secret-test-secret-test-secret")

from app.main import create_app  # noqa: E402


@pytest.fixture
def client():
    return TestClient(create_app())
