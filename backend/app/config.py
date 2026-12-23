from pydantic import Field
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://twiggy_user:your_strong_password@localhost:5432/twiggy"
    port: int = 8080
    dev_origin: str | None = None
    public_origin: str = "http://localhost:8080"
    secret_key: str = Field(min_length=32)
    cookie_secure: bool = False
    token_expire_minutes: int = 60 * 24

    groq_api_key: str = ""
    groq_model: str = "openai/gpt-oss-120b"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()
