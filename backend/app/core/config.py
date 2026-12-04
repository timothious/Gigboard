from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Config(BaseSettings):
    model_config = SettingsConfigDict(env_file=None, extra="ignore")

    database_url: str
    secret_key: str
    debug: bool = False
    files_dir: Path = Path("/data/files")
    backup_dir: Path = Path("/data/backups")
    allowed_origin: str | None = None
    # Where the browser reaches the app; Google redirects back to it after OAuth consent.
    public_url: str = "http://localhost:18480"
    cookie_secure: bool = False
    max_upload_bytes: int = 50 * 1024 * 1024
    access_token_minutes: int = 15
    refresh_token_days: int = 30


@lru_cache
def get_config() -> Config:
    return Config()
