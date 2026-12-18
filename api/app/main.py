from fastapi import Depends, FastAPI

from app.auth import get_current_user
from app.models import User


def create_app() -> FastAPI:
    app = FastAPI(title="Quest-AI API")

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    @app.get("/me")
    def me(user: User = Depends(get_current_user)) -> dict:
        return {"email": user.email}

    return app


app = create_app()
