from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str = "postgresql+psycopg://quest:dev@localhost:5442/app"
    api_jwt_secret: str
    openrouter_api_key: str | None = None
    openrouter_model: str = "z-ai/glm-5.3:free"


@lru_cache
def get_settings() -> Settings:
    return Settings()
