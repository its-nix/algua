from __future__ import annotations

from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="ALGUA_", env_file=".env", extra="ignore")

    # Root of the private data store (snapshots, manifest). env: ALGUA_DATA_DIR.
    data_dir: Path = Path("data")
    # Exchange calendar code used by `algua.calendar.factory`. env: ALGUA_EXCHANGE.
    exchange: str = "XNYS"
    # Optional external alert command; the JSON payload arrives on stdin
    # (`algua.observability.alerts`). env: ALGUA_ALERT_CMD.
    alert_cmd: str | None = None


def get_settings() -> Settings:
    """Fresh Settings each call (re-reads env; keeps tests isolated)."""
    return Settings()
