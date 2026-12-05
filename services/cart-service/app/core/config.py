from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    SERVICE_NAME: str = "cart-service"
    SERVICE_PORT: int = 8005
    LOG_LEVEL: str = "INFO"

    REDIS_URL: str = "redis://localhost:6379/0"
    CART_TTL_SECONDS: int = 604800

    PRODUCT_SERVICE_URL: str = "http://localhost:8002"
    INVENTORY_SERVICE_URL: str = "http://localhost:8004"
    HTTP_TIMEOUT_SECONDS: float = 3.0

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
