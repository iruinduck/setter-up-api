from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "Setter Up API"
    MONGODB_URL: str = "mongodb://localhost:27017"
    MONGODB_DB_NAME: str = "setter_up_dev"
    API_V1_PREFIX: str = "/api/v1"

    # Auth / JWT. SECRET_KEY must be overridden in production via .env; the
    # default is only a non-secret so the app boots in dev without crashing.
    SECRET_KEY: str = "dev-insecure-secret-change-me"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 60 * 24

    # Bcrypt cost factor. Kept at 12 to balance security vs request latency;
    # tunable via env for higher-security deployments.
    BCRYPT_ROUNDS: int = 12


settings = Settings()