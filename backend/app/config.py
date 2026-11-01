"""Конфігурація застосунку: значення беруться зі змінних середовища (.env)."""
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_name: str = "Cybersecurity AI Platform"
    api_prefix: str = "/api/v1"
    database_url: str = "sqlite:///./local.db"  # резервне значення для локального запуску без Docker
    cors_origins: str = "http://localhost:5173"

    # Автентифікація (JWT). У робочому середовищі секрет має бути довгим і випадковим
    jwt_secret: str = "change-me-in-dev-change-me-in-dev-0123456789"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60

    # Обмеження завантаження файлів із трафіком
    upload_max_bytes: int = 25 * 1024 * 1024
    traffic_batch_max_rows: int = 100_000

    # Початковий адміністратор (створюється командою python -m app.seed)
    admin_email: str = "admin@example.com"
    admin_password: str = ""  # навмисно без значення за замовчуванням

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
