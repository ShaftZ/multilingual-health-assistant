from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings
from sqlalchemy import URL


class Settings(BaseSettings):
    secrets_dir: Path = Path("/run/secrets")
    postgres_host: str = "localhost"
    postgres_user: str = "health"
    postgres_db: str = "health"
    redis_host: str = "localhost"
    database_url: str | None = None
    allowed_origins: list[str] = ["http://localhost:3000", "http://localhost:8000"]
    cookie_secure: bool = True
    session_days: int = 30
    login_attempts: int = 5
    login_window_seconds: int = 900
    policy_version: str = "2026-12"
    stt_model_dir: Path = Path("/models/whisper-small")
    stt_max_bytes: int = 2_000_000
    stt_max_seconds: int = 30
    voice_requests_per_minute: int = 20
    tts_model_dir: Path = Path("/models/piper")
    tts_voices: dict[str, str] = {
        "tr": "tr_TR-dfki-medium",
        "de": "de_DE-thorsten-medium",
    }
    tts_length_scale: float = 1.25
    speech_output_per_minute: int = 30
    critical_systolic_low: int = 85
    critical_systolic_high: int = 180
    critical_glucose_low: int = 60
    critical_glucose_high: int = 300
    vapid_subject: str = "mailto:admin@example.com"

    def secret(self, name: str) -> str:
        return (self.secrets_dir / name).read_text(encoding="utf-8").strip()

    def sqlalchemy_url(self) -> str | URL:
        if self.database_url:
            return self.database_url
        return URL.create(
            "postgresql+psycopg",
            username=self.postgres_user,
            password=self.secret("postgres_password"),
            host=self.postgres_host,
            database=self.postgres_db,
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()
