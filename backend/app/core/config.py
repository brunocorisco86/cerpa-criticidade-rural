from functools import lru_cache

from pydantic import Field, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_INSECURE_SECRET_MARKERS = (
    "change-me",
    "replace-with",
    "example",
    "changeme",
    "secret-key",
    "default",
)


class Settings(BaseSettings):
    """Minimal infrastructure bootstrap settings.

    Business/operational parameters live in PostgreSQL (system_settings and
    criticality_weights) and are managed exclusively by ADMIN_COOP via RBAC.

    In APP_ENV=production, insecure defaults and SQLite fallbacks are rejected
    at startup with a generic error that never echoes secret values.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=True,
    )

    APP_ENV: str = Field(default="production")
    DATABASE_URL: str = Field(default="")
    JWT_SECRET_KEY: str = Field(default="")
    JWT_ALGORITHM: str = Field(default="HS256")
    ACCESS_TOKEN_EXPIRE_MINUTES: int = Field(default=30, ge=5, le=240)
    REFRESH_TOKEN_EXPIRE_DAYS: int = Field(default=7, ge=1, le=30)
    CORS_ORIGINS: str = Field(default="")
    EXPOSE_API_DOCS: bool = Field(default=False)

    # Tiny DB pool tuned for 128MB RAM PoC container
    DB_POOL_SIZE: int = Field(default=2, ge=1, le=10)
    DB_MAX_OVERFLOW: int = Field(default=2, ge=0, le=10)

    # Used ONLY by scripts/seed.py on first boot; remove after seeding.
    BOOTSTRAP_ADMIN_CPF: str | None = Field(default=None)
    BOOTSTRAP_ADMIN_NAME: str = Field(default="Administrador CERPA")
    BOOTSTRAP_ADMIN_PASSWORD: str | None = Field(default=None)

    # Optional master key for encrypting sensitive system_settings in DB
    SETTINGS_ENCRYPTION_KEY: str | None = Field(default=None)

    @property
    def cors_origin_list(self) -> list[str]:
        if not self.CORS_ORIGINS:
            return []
        return [item.strip() for item in self.CORS_ORIGINS.split(",") if item.strip()]

    @property
    def is_production(self) -> bool:
        return self.APP_ENV.lower() == "production"

    @model_validator(mode="after")
    def validate_runtime_configuration(self) -> "Settings":
        env = self.APP_ENV.lower().strip()
        if env not in {"production", "development", "test"}:
            raise ValueError("APP_ENV inválido. Use production, development ou test.")

        if self.is_production:
            issues: list[str] = []

            db_url = (self.DATABASE_URL or "").strip()
            if not db_url or not (
                db_url.startswith("postgresql+asyncpg://")
                or db_url.startswith("postgresql://")
            ):
                issues.append("DATABASE_URL (PostgreSQL obrigatório em produção)")

            jwt_key = (self.JWT_SECRET_KEY or "").strip()
            lower_key = jwt_key.lower()
            if len(jwt_key) < 32 or any(marker in lower_key for marker in _INSECURE_SECRET_MARKERS):
                issues.append("JWT_SECRET_KEY (mínimo 32 caracteres aleatórios)")

            origins = self.cors_origin_list
            if not origins or "*" in origins:
                issues.append("CORS_ORIGINS (origens explícitas obrigatórias, sem '*')")

            if issues:
                raise ValueError(
                    "Configuração de produção inválida ou incompleta: " + "; ".join(issues)
                )
        else:
            if not self.DATABASE_URL:
                self.DATABASE_URL = "sqlite+aiosqlite:///./cerpa_local.db"
            if not self.JWT_SECRET_KEY:
                self.JWT_SECRET_KEY = "dev-only-non-production-placeholder-key-32b"
            if not self.CORS_ORIGINS:
                self.CORS_ORIGINS = "http://localhost:5173"

        return self


@lru_cache
def get_settings() -> Settings:
    return Settings()
