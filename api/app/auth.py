import jwt
from fastapi import Depends, Header, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db import get_db
from app.models import User


def get_current_user(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> User:
    """Verify the short-lived HS256 token the web app signs, then upsert the user by email."""
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(401, "Missing bearer token")
    try:
        claims = jwt.decode(
            authorization.removeprefix("Bearer "),
            get_settings().api_jwt_secret,
            algorithms=["HS256"],
            options={"require": ["exp", "email"]},
        )
    except jwt.PyJWTError:
        raise HTTPException(401, "Invalid or expired token")

    email = claims["email"].lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email, name=claims.get("name"))
        db.add(user)
        db.commit()
    return user
