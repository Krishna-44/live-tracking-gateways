from __future__ import annotations

from pathlib import Path

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(Path(__file__).resolve().parents[1] / ".env"),
        extra="ignore",
    )

    app_name: str = "Industrial RTLS Platform"
    env: str = "development"
    api_host: str = "0.0.0.0"
    api_port: int = 8000
    database_url: str = "sqlite+aiosqlite:///./industrial_rtls.db"
    cors_origins: str = "http://localhost:3000"

    simulation_tick_seconds: float = Field(default=1.0, gt=0.1)
    max_speed_mps: float = 2.5

    mqtt_enabled: bool = False
    mqtt_host: str = "localhost"
    mqtt_port: int = 1883
    mqtt_topic: str = "minew/+/data"
    mqtt_username: str | None = None
    mqtt_password: str | None = None

    cameras_enabled: bool = False
    camera_fps: float = 6.0

    redis_enabled: bool = False
    redis_url: str = "redis://localhost:6379/0"

    @property
    def cors_origin_list(self) -> list[str]:
        return [x.strip() for x in self.cors_origins.split(",") if x.strip()]


settings = Settings()

