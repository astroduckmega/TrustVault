from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    database_url: str = "postgresql://tv_app:tv_app_dev_pw@localhost:5432/trustvault"
    migrator_database_url: str = "postgresql://tv_migrator:tv_migrator_dev_pw@localhost:5432/trustvault"
    audit_hmac_key: str = "dev-only-audit-hmac-key-replace-in-production-0000000000000000"
    app_origin: str = "http://localhost:5173"
    cookie_secure: bool = False
    storage_dir: str = "./data/trustvault_files"
    checkpoint_file: str = "./data/trustvault_checkpoints/audit_checkpoint.json"
    max_upload_bytes: int = 20 * 1024 * 1024

    session_ttl_hours: int = 24
    render_timeout_seconds: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()
