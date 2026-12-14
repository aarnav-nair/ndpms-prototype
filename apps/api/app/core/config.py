from functools import lru_cache
from pathlib import Path

from pydantic_settings import BaseSettings, SettingsConfigDict

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_SQLITE_PATH = (REPO_ROOT / "ndpms_demo.db").as_posix()


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(REPO_ROOT / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    app_env: str = "local-demo"
    demo_mode: bool = True
    default_currency: str = "INR"
    display_timezone: str = "Asia/Kolkata"
    database_url: str = f"sqlite+pysqlite:///{DEFAULT_SQLITE_PATH}"
    jwt_secret_key: str = "local-demo-only-change-before-any-shared-deployment-key-01"
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 480
    cors_origins: str = "http://localhost:5173,http://127.0.0.1:5173"
    rate_limit_login_per_min: int = 30

    @property
    def resolved_database_url(self) -> str:
        prefix = "sqlite+pysqlite:///./"
        if self.database_url.startswith(prefix):
            rel = self.database_url[len(prefix) :]
            return f"sqlite+pysqlite:///{(REPO_ROOT / rel).as_posix()}"
        prefix2 = "sqlite:///./"
        if self.database_url.startswith(prefix2):
            rel = self.database_url[len(prefix2) :]
            return f"sqlite:///{(REPO_ROOT / rel).as_posix()}"
        return self.database_url

    @property
    def cors_origin_list(self) -> list[str]:
        return [o.strip() for o in self.cors_origins.split(",") if o.strip()]


@lru_cache
def get_settings() -> Settings:
    return Settings()
