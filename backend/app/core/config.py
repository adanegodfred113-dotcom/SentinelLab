"""SentinelLab application configuration."""

from __future__ import annotations

from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict


BACKEND_DIR = Path(__file__).resolve().parents[2]
PROJECT_ROOT = BACKEND_DIR.parent


class Settings(BaseSettings):
    """Typed runtime settings loaded from environment or .env file."""

    model_config = SettingsConfigDict(
        env_prefix="SENTINELLAB_",
        env_file=str(BACKEND_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_name: str = "SentinelLab"
    app_version: str = "1.0.0"
    env: str = "development"
    host: str = "127.0.0.1"
    port: int = 8000
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    db_path: str = "./data/sentinellab.db"
    lan_passcode: str = ""
    sim_tick_seconds: float = 2.0
    monitor_interval_seconds: float = 3.0
    log_level: str = "INFO"

    @property
    def resolved_db_path(self) -> Path:
        raw = Path(self.db_path)
        return raw if raw.is_absolute() else (BACKEND_DIR / raw).resolve()

    @property
    def reports_dir(self) -> Path:
        path = (BACKEND_DIR / "data" / "reports").resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def backups_dir(self) -> Path:
        path = (BACKEND_DIR / "backups").resolve()
        path.mkdir(parents=True, exist_ok=True)
        return path

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


settings = Settings()
