import os
from copy import deepcopy
from pathlib import Path

import yaml
from pydantic import BaseModel, Field, field_validator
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

SUPPORTED_LOG_LEVELS = {"DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"}

DEFAULT_SENSOR_CONFIG = {
    "cpu_temp": {
        "paths": [
            "/sys/class/thermal/thermal_zone0/temp",
            "/sys/class/thermal/thermal_zone1/temp",
        ],
        "unit": "celsius",
        "divisor": 1000,
        "description": "CPU temperature in Celsius",
        "tags": {"sensor": "thermal_zone0"},
    },
    "cpu_frequency": {
        "paths": [
            "/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq",
            "/sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq",
        ],
        "unit": "mhz",
        "divisor": 1000,
        "description": "CPU frequency in MHz",
        "tags": {"cpu": "cpu0"},
    },
}


class CollectorSettings(BaseSettings):
    """Collector service settings."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    interval_seconds: int = Field(default=10, gt=0, validation_alias="COLLECTOR_INTERVAL")
    log_level: str = Field(default="INFO", validation_alias="COLLECTOR_LOG_LEVEL")
    metrics_port: int = Field(
        default=5000, ge=1, le=65535, validation_alias="COLLECTOR_METRICS_PORT"
    )

    @field_validator("log_level")
    @classmethod
    def validate_log_level(cls, value: str) -> str:
        normalized = value.upper()
        if normalized not in SUPPORTED_LOG_LEVELS:
            supported = ", ".join(sorted(SUPPORTED_LOG_LEVELS))
            raise ValueError(f"log_level must be one of: {supported}")
        return normalized


class InfluxDBSettings(BaseSettings):
    """InfluxDB connection settings."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    url: str = Field(default="http://influxdb:8086", validation_alias="INFLUXDB_URL")
    org: str = Field(default="raspberry-pi", validation_alias="INFLUXDB_ORG")
    bucket: str = Field(default="raspberry_pi", validation_alias="INFLUXDB_BUCKET")
    token: str = Field(validation_alias="INFLUXDB_TOKEN", min_length=1)
    timeout_seconds: int = Field(default=10, gt=0, validation_alias="INFLUXDB_TIMEOUT")


class SensorSettings(BaseModel):
    """Sensor configuration settings."""

    paths: list[str] = Field(min_length=1)
    unit: str = Field(default="raw", min_length=1)
    divisor: float = Field(default=1.0, gt=0)
    description: str = ""
    tags: dict[str, str] = Field(default_factory=dict)

    @field_validator("paths", mode="before")
    @classmethod
    def ensure_list(cls, value: object) -> object:
        if isinstance(value, str):
            return [value]
        return value

    @field_validator("paths")
    @classmethod
    def validate_paths(cls, value: list[str]) -> list[str]:
        cleaned = [path.strip() for path in value]
        if any(not path for path in cleaned):
            raise ValueError("sensor paths must not be empty")
        return cleaned


class RetentionSettings(BaseSettings):
    """InfluxDB retention settings from collector configuration."""

    days: int = Field(default=30, gt=0)


class Settings(BaseSettings):
    """Application settings loaded from YAML and environment."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    collector: CollectorSettings = Field(default_factory=CollectorSettings)
    influxdb: InfluxDBSettings = Field(default_factory=InfluxDBSettings)
    retention: RetentionSettings = Field(default_factory=RetentionSettings)
    sensors: dict[str, SensorSettings] = Field(default_factory=dict)

    @classmethod
    def from_yaml(cls, config_path: Path) -> "Settings":
        """Load settings from YAML config file."""
        if config_path.exists():
            with config_path.open(encoding="utf-8") as f:
                yaml_config = yaml.safe_load(f) or {}
        else:
            yaml_config = {}

        if not isinstance(yaml_config, dict):
            raise ValueError(f"Expected mapping in config file: {config_path}")

        _merge_default_sensors(yaml_config)
        _apply_env_overrides(yaml_config)
        return cls(**yaml_config)

    def get_sensor(self, sensor_name: str) -> SensorSettings:
        """Get typed sensor configuration by name."""
        return self.sensors[sensor_name]

    def get_sensor_paths(self, sensor_name: str) -> list[str]:
        """Get sensor paths from config."""
        sensor = self.sensors.get(sensor_name)
        return sensor.paths if sensor else []


def _merge_default_sensors(yaml_config: dict) -> None:
    """Add default known sensors while preserving explicit YAML overrides."""
    sensors = yaml_config.get("sensors")
    if sensors is None:
        yaml_config["sensors"] = deepcopy(DEFAULT_SENSOR_CONFIG)
        return

    if not isinstance(sensors, dict):
        return

    merged_sensors = deepcopy(DEFAULT_SENSOR_CONFIG)
    for sensor_name, sensor_config in sensors.items():
        if isinstance(sensor_config, dict) and isinstance(merged_sensors.get(sensor_name), dict):
            merged_sensors[sensor_name].update(sensor_config)
        else:
            merged_sensors[sensor_name] = sensor_config
    yaml_config["sensors"] = merged_sensors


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
    default_path = Path(__file__).resolve().parents[2] / "config.yaml"
    return Settings.from_yaml(default_path)
