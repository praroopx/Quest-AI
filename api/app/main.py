from fastapi import FastAPI


def create_app() -> FastAPI:
    app = FastAPI(title="Quest-AI API")

    @app.get("/health")
    def health() -> dict:
        return {"ok": True}

    return app


app = create_app()
