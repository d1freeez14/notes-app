from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

_WEAK_JWT_SECRETS = {
    "change-me",
    "change-me-in-production",
    "changeme",
    "default",
    "replace-with-at-least-32-random-characters",
    "secret",
    "test-secret",
}


class Settings(BaseSettings):
    database_url: str = "postgresql+psycopg2://postgres:postgres@localhost:5432/notes"
    jwt_secret: str
    jwt_expire_minutes: int = 60 * 24
    cors_origins: str = "http://localhost:5173"

    # Telegram reminders (all optional — the app boots and works without a token).
    telegram_bot_token: str | None = None
    telegram_api_base: str = "https://api.telegram.org"
    reminder_poll_seconds: int = 60

    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    @field_validator("jwt_secret")
    @classmethod
    def validate_jwt_secret(cls, value: str) -> str:
        secret = value.strip()
        if secret.lower() in _WEAK_JWT_SECRETS or len(secret) < 32:
            raise ValueError(
                "JWT_SECRET must be at least 32 characters and must not use a placeholder value"
            )
        return secret

    @field_validator("telegram_bot_token")
    @classmethod
    def _blank_token_is_none(cls, value: str | None) -> str | None:
        # In Docker, TELEGRAM_BOT_TOKEN defaults to "" (empty string). Normalise
        # blank values to None so the `str | None` contract is honest and a
        # plain `if settings.telegram_bot_token` means "configured".
        if value is None:
            return None
        return value.strip() or None


settings = Settings()
