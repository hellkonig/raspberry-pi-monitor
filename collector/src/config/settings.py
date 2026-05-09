import os
from pathlib import Path
from typing import Optional, List

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class CollectorSettings(BaseSettings):
    """Collector service settings."""

    interval_seconds: int = Field(default=10, validation_alias="COLLECTOR_INTERVAL")
    log_level: str = Field(default="INFO", validation_alias="COLLECTOR_LOG_LEVEL")
    metrics_port: int = Field(default=5000, validation_alias="COLLECTOR_METRICS_PORT")


class InfluxDBSettings(BaseSettings):
    """InfluxDB connection settings."""

    url: str = Field(default="http://influxdb:8086", validation_alias="INFLUXDB_URL")
    org: str = Field(default="raspberry-pi", validation_alias="INFLUXDB_ORG")
    bucket: str = Field(default="raspberry_pi", validation_alias="INFLUXDB_BUCKET")
    token: Optional[str] = Field(default=None, validation_alias="INFLUXDB_TOKEN")
    timeout_seconds: int = Field(default=10, validation_alias="INFLUXDB_TIMEOUT")


class SensorSettings(BaseSettings):
    """Sensor configuration settings."""

    paths: List[str] = Field(default_factory=list)
    unit: str = "celsius"
    divisor: float = 1.0
    description: str = ""

    @field_validator("paths", mode="before")
    @classmethod
    def ensure_list(cls, v):
        if isinstance(v, str):
            return [v]
        return v or []


class Settings(BaseSettings):
    """Application settings loaded from YAML and environment."""

    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    collector: CollectorSettings = Field(default_factory=CollectorSettings)
    influxdb: InfluxDBSettings = Field(default_factory=InfluxDBSettings)
    sensors: dict = Field(default_factory=dict)

    @classmethod
    def from_yaml(cls, config_path: Path) -> "Settings":
        """Load settings from YAML config file."""
        if not config_path.exists():
            return cls()

        with open(config_path, "r") as f:
            yaml_config = yaml.safe_load(f)

        # Convert sensor paths to proper format
        if "sensors" in yaml_config:
            for sensor_name, sensor_config in yaml_config["sensors"].items():
                if isinstance(sensor_config, dict) and "paths" in sensor_config:
                    sensor_config["paths"] = sensor_config["paths"]

        # Override with environment variables
        return cls(**yaml_config)

    def get_sensor_paths(self, sensor_name: str) -> List[str]:
        """Get sensor paths from config."""
        sensor = self.sensors.get(sensor_name, {})
        if isinstance(sensor, dict):
            return sensor.get("paths", [])
        return []


def get_settings(config_path: Optional[str] = None) -> Settings:
    """Get application settings."""
    if config_path:
        return Settings.from_yaml(Path(config_path))
    # Default to config.yaml in collector directory
    default_path = Path(__file__).parent.parent / "config.yaml"
    return Settings.from_yaml(default_path)
