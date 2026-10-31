"""Конфігурація застосунку: значення беруться зі змінних середовища (.env)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Cybersecurity AI Platform"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./local.db"  # резервне значення для локального запуску без Docker
    cors_origins: str = "http://localhost:5173"
    jwt_secret: str = "change-me-in-dev"

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
