from datetime import timedelta

from tests.conftest import make_token


def bearer(t):
    return {"Authorization": f"Bearer {t}"}


def test_valid_token_creates_user(client):
    r = client.get("/me", headers=bearer(make_token("a@x.com")))
    assert r.status_code == 200 and r.json() == {"email": "a@x.com"}


def test_missing_token(client):
    assert client.get("/me").status_code == 401


def test_expired_token(client):  # Review Focus 5
    t = make_token("a@x.com", exp_delta=timedelta(seconds=-1))
    assert client.get("/me", headers=bearer(t)).status_code == 401


def test_wrong_secret(client):  # Review Focus 5
    t = make_token("a@x.com", secret="not-the-secret-not-the-secret-xx")
    assert client.get("/me", headers=bearer(t)).status_code == 401
