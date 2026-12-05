from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    SERVICE_NAME: str = "auth-service"
    SERVICE_PORT: int = 8001
    LOG_LEVEL: str = "INFO"

    DATABASE_PRIMARY_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/auth_db"
    DATABASE_REPLICA_URL: str | None = None

    JWT_SECRET_KEY: str = "change-me-in-env-dev-secret-key-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    INTERNAL_SERVICE_TOKEN: str = "change-me-internal-service-token"
    USER_SERVICE_URL: str = "http://localhost:8008"
    HTTP_TIMEOUT_SECONDS: float = 3.0

    CORS_ORIGINS: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
