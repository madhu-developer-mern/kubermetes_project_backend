from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    SERVICE_NAME: str = "notification-service"
    SERVICE_PORT: int = 8007
    LOG_LEVEL: str = "INFO"

    DATABASE_PRIMARY_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/notification_db"
    DATABASE_REPLICA_URL: str | None = None

    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
    KAFKA_CONSUMER_GROUP: str = "notification-service-group"
    KAFKA_ENABLED: bool = False

    JWT_SECRET_KEY: str = "change-me-in-env-dev-secret-key-min-32-chars"
    JWT_ALGORITHM: str = "HS256"
    INTERNAL_SERVICE_TOKEN: str = "change-me-internal-service-token"

    CORS_ORIGINS: str = "http://localhost:5173"

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.CORS_ORIGINS.split(",") if origin.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
