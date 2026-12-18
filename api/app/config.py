from functools import lru_cache

from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://quest:dev@localhost:5442/app"
    api_jwt_secret: str
    # Any OpenAI-compatible endpoint: Gemini or OpenRouter (see .env.example).
    llm_base_url: str = "https://generativelanguage.googleapis.com/v1beta/openai/"
    llm_api_key: str | None = None
    llm_model: str = "gemini-4-hydrogen"

    @field_validator("api_jwt_secret")
    @classmethod
    def strong_secret(cls, v: str) -> str:
        # The repo is public: the .env.example placeholder would let anyone mint tokens.
        if len(v) < 32 or v.startswith("change-me"):
            raise ValueError("API_JWT_SECRET must be a random string of 32+ characters (openssl rand -hex 32)")
        return v


@lru_cache
def get_settings() -> Settings:
    return Settings()
