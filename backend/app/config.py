from pathlib import Path

from pydantic import SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="RAINAI_", env_file=".env", extra="ignore")

    data_dir: Path = Path("./data")
    default_dialect: str = "databricks"
    confidence_threshold: int = 95
    profile_rows: int = 1000
    llm_model: str | None = None
    session_hours: int = 12  # sign in again after this long
    cookie_secure: bool = False  # set to true when the app is served over HTTPS
    # Databricks. Leave the host empty to work with files and simulated deployments.
    databricks_host: str | None = None
    databricks_warehouse_id: str | None = None
    databricks_token: SecretStr | None = None          # either a token,
    databricks_client_id: str | None = None            # or a service principal (recommended)
    databricks_client_secret: SecretStr | None = None
    databricks_source_catalogs: str = ""               # catalogs people may read from, separated by commas
    databricks_dev_catalog: str | None = None          # where DEV and TEST deployments load
    databricks_test_catalog: str | None = None
    databricks_load_minutes: float = 30                # stop a load that takes longer
    ui_dir: Path | None = None  # built frontend to serve at /


settings = Settings()
