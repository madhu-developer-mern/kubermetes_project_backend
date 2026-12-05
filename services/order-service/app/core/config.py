from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    SERVICE_NAME: str = "order-service"
    SERVICE_PORT: int = 8003
    LOG_LEVEL: str = "INFO"

    DATABASE_PRIMARY_URL: str = "postgresql+psycopg://postgres:postgres@localhost:5432/order_db"
    DATABASE_REPLICA_URL: str | None = None

    PRODUCT_SERVICE_URL: str = "http://localhost:8002"
    INVENTORY_SERVICE_URL: str = "http://localhost:8004"
    CART_SERVICE_URL: str = "http://localhost:8005"
    PAYMENT_SERVICE_URL: str = "http://localhost:8006"
    HTTP_TIMEOUT_SECONDS: float = 5.0

    KAFKA_BOOTSTRAP_SERVERS: str = "localhost:9092"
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
