from functools import lru_cache

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Minimal infrastructure bootstrap settings.

    Business/operational parameters live in PostgreSQL (system_settings and
    criticality_weights) and are managed exclusively by ADMIN_COOP via RBAC.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_ENV: str = Field(default="production")
    DATABASE_URL: str = Field(default="sqlite+aiosqlite:///./cerpa_local.db")
    JWT_SECRET_KEY: str = Field(default="change-me-in-env-at-least-32-chars-long")
    JWT_ALGORITHM: str = Field(default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=5, le=240)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=30)
    CORS_ORIGINS: str = Field(default="http://localhost:5173")
    EXPOSE_API_DOCS: bool = Field(default=False)

    # Tiny DB pool tuned for 128MB RAM PoC container
    DB_POOL_SIZE: int = Field(default=2, ge=1, le=10)
    DB_MAX_OVERFLOW: int = Field(default=2, ge=0, le=10)

    # Used ONLY by scripts/seed.py on first boot
    BOOTSTRAP_ADMIN_CPF: str | None = Field(default=None)
    BOOTSTRAP_ADMIN_NAME: str = Field(default="Administrador CERPA")
    BOOTSTRAP_ADMIN_PASSWORD: str | None = Field(default=None)

    # Optional master key for encrypting sensitive system_settings in DB
    SETTINGS_ENCRYPTION_KEY: str | None = Field(default=None)

    @property
    def cors_origin_list(self) -> list[str]:
        return [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()
