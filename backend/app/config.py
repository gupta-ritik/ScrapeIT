import os
from pathlib import Path

from pydantic import BaseModel, Field, field_validator

ROOT = Path(__file__).resolve().parents[2]


class Settings(BaseModel):
    database_url: str = str(ROOT / ".scrapeit.sqlite3")
    redis_url: str | None = None
    demo: bool = True
    feed_config: str | None = None
    web_origins: list[str] = ["http://localhost:3000", "http://127.0.0.1:3000"]
    provider_timeout: float = Field(default=2, gt=0, le=30)
    cache_seconds: int = Field(default=45, ge=1, le=3600)
    worker_interval: int = Field(default=300, ge=10)

    @field_validator("database_url")
    @classmethod
    def database_supported(cls, value: str) -> str:
        if not value or ("://" in value and not value.startswith(("postgres://", "postgresql://"))):
            raise ValueError("Use a filesystem path or a PostgreSQL connection URL")
        return value

    @classmethod
    def from_env(cls) -> "Settings":
        env = os.environ
        overrides: dict[str, object] = {}
        for field in ("database_url", "redis_url", "demo", "feed_config", "provider_timeout",
                      "cache_seconds", "worker_interval"):
            key = f"SCRAPEIT_{field.upper()}"
            if key in env:
                overrides[field] = env[key]
        if "SCRAPEIT_WEB_ORIGINS" in env:
            overrides["web_origins"] = [
                origin.strip() for origin in env["SCRAPEIT_WEB_ORIGINS"].split(",") if origin.strip()
            ]
        return cls.model_validate(overrides)
