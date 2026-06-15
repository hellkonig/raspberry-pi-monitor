import os
from pathlib import Path

import yaml
from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

ENV_OVERRIDES = {
    "COLLECTOR_INTERVAL": ("collector", "interval_seconds"),
    "COLLECTOR_LOG_LEVEL": ("collector", "log_level"),
    "COLLECTOR_METRICS_PORT": ("collector", "metrics_port"),
    "INFLUXDB_URL": ("influxdb", "url"),
    "INFLUXDB_ORG": ("influxdb", "org"),
    "INFLUXDB_BUCKET": ("influxdb", "bucket"),
    "INFLUXDB_TOKEN": ("influxdb", "token"),
    "INFLUXDB_TIMEOUT": ("influxdb", "timeout_seconds"),
}


class CollectorSettings(BaseSettings):
    """Collector service settings."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    interval_seconds: int = Field(default=10, validation_alias="COLLECTOR_INTERVAL")
    log_level: str = Field(default="INFO", validation_alias="COLLECTOR_LOG_LEVEL")
    metrics_port: int = Field(default=5000, validation_alias="COLLECTOR_METRICS_PORT")


class InfluxDBSettings(BaseSettings):
    """InfluxDB connection settings."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    url: str = Field(default="http://influxdb:8086", validation_alias="INFLUXDB_URL")
    org: str = Field(default="raspberry-pi", validation_alias="INFLUXDB_ORG")
    bucket: str = Field(default="raspberry_pi", validation_alias="INFLUXDB_BUCKET")
    token: str | None = Field(default=None, validation_alias="INFLUXDB_TOKEN")
    timeout_seconds: int = Field(default=10, validation_alias="INFLUXDB_TIMEOUT")


class SensorSettings(BaseSettings):
    """Sensor configuration settings."""

    paths: list[str] = Field(default_factory=list)
    unit: str = "celsius"
    divisor: float = 1.0
    description: str = ""

    @field_validator("paths", mode="before")
    @classmethod
    def ensure_list(cls, v: object) -> object:
        if isinstance(v, str):
            return [v]
        return v or []


class RetentionSettings(BaseSettings):
    """InfluxDB retention settings from collector configuration."""

    days: int = 30


class Settings(BaseSettings):
    """Application settings loaded from YAML and environment."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    collector: CollectorSettings = Field(default_factory=CollectorSettings)
    influxdb: InfluxDBSettings = Field(default_factory=InfluxDBSettings)
    retention: RetentionSettings = Field(default_factory=RetentionSettings)
    sensors: dict = Field(default_factory=dict)

    @classmethod
    def from_yaml(cls, config_path: Path) -> "Settings":
        """Load settings from YAML config file."""
        if not config_path.exists():
            return cls()

        with config_path.open(encoding="utf-8") as f:
            yaml_config = yaml.safe_load(f) or {}

        if not isinstance(yaml_config, dict):
            raise ValueError(f"Expected mapping in config file: {config_path}")

        # Convert sensor paths to proper format
        if isinstance(yaml_config.get("sensors"), dict):
            for sensor_name, sensor_config in yaml_config["sensors"].items():
                if isinstance(sensor_config, dict) and "paths" in sensor_config:
                    sensor_config["paths"] = SensorSettings(**sensor_config).paths

        _apply_env_overrides(yaml_config)
        return cls(**yaml_config)

    def get_sensor_paths(self, sensor_name: str) -> list[str]:
        """Get sensor paths from config."""
        sensor = self.sensors.get(sensor_name, {})
        if isinstance(sensor, dict):
            return sensor.get("paths", [])
        return []


def _apply_env_overrides(yaml_config: dict) -> None:
    """Apply environment variables after YAML so deployment env wins."""
    for env_name, (section_name, field_name) in ENV_OVERRIDES.items():
        value = os.environ.get(env_name)
        if value is None:
            continue

        section = yaml_config.setdefault(section_name, {})
        if not isinstance(section, dict):
            section = {}
            yaml_config[section_name] = section
        section[field_name] = value


def get_settings(config_path: str | None = None) -> Settings:
    """Get application settings."""
    if config_path:
        return Settings.from_yaml(Path(config_path))
    # Default to config.yaml in collector directory
    default_path = Path(__file__).parent.parent / "config.yaml"
    return Settings.from_yaml(default_path)
