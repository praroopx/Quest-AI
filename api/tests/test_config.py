import pytest
from pydantic import ValidationError

from app.config import Settings


@pytest.mark.parametrize("bad", ["change-me-to-a-long-random-string-32chars", "short"])
def test_rejects_placeholder_or_short_jwt_secret(bad):  # review I4
    with pytest.raises(ValidationError):
        Settings(api_jwt_secret=bad)


def test_accepts_long_random_secret():
    assert Settings(api_jwt_secret="x" * 32).api_jwt_secret == "x" * 32
