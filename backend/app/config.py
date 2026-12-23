from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg://twiggy_user:your_strong_password@localhost:5432/twiggy"
    port: int = 8080
    public_origin: str = "http://localhost:8080"
    secret_key: str = "dev-secret-change-in-production"
    cookie_secure: bool = False
    token_expire_minutes: int = 60 * 24

    groq_api_key: str = ""
    groq_model: str = "llama-3.3-70b-versatile"

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")


@lru_cache
def get_settings() -> Settings:
    return Settings()