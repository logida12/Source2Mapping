from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RAINAI_", env_file=".env", extra="ignore")

    data_dir: Path = Path("./data")
    default_dialect: str = "databricks"
    confidence_threshold: int = 95
    profile_rows: int = 1000
    llm_model: str | None = None
    ui_dir: Path | None = None  # built frontend to serve at /


settings = Settings()
