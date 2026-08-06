import os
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

DEFAULT_TEMPERATURE_PATHS = (
    "/sys/class/thermal/thermal_zone0/temp",
    "/sys/class/thermal/thermal_zone1/temp",
)
DEFAULT_FREQUENCY_PATHS = (
    "/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq",
    "/sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq",
)
CPU_TEMPERATURE_SENSOR = "cpu_temp"
CPU_FREQUENCY_SENSOR = "cpu_frequency"


class CollectorSettings(BaseSettings):
    """Settings that control collector scheduling, logging, and HTTP metrics."""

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
        """Normalize and validate the configured Python logging level.

        Args:
            value: Log level from YAML, environment variables, or the default value.

        Returns:
            The upper-case log level accepted by the standard `logging` module.

        Raises:
            ValueError: If the configured level is not supported.
        """
        normalized = value.strip().upper()
        if normalized not in SUPPORTED_LOG_LEVELS:
            supported = ", ".join(sorted(SUPPORTED_LOG_LEVELS))
            raise ValueError(f"unsupported log_level {normalized!r}; expected one of: {supported}")
        return normalized


class InfluxDBSettings(BaseSettings):
    """Settings required to write collected metrics to InfluxDB."""

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    url: str = Field(default="http://influxdb:8086", validation_alias="INFLUXDB_URL")
    org: str = Field(default="raspberry-pi", validation_alias="INFLUXDB_ORG")
    bucket: str = Field(default="raspberry_pi", validation_alias="INFLUXDB_BUCKET")
    token: str = Field(validation_alias="INFLUXDB_TOKEN", min_length=1)
    timeout_seconds: int = Field(default=10, gt=0, validation_alias="INFLUXDB_TIMEOUT")

    @field_validator("token")
    @classmethod
    def validate_token(cls, value: str) -> str:
        """Reject missing or whitespace-only InfluxDB tokens at startup.

        Args:
            value: Token supplied by YAML or the `INFLUXDB_TOKEN` environment variable.

        Returns:
            The token with surrounding whitespace removed.

        Raises:
            ValueError: If the token is empty after trimming whitespace.
        """
        stripped = value.strip()
        if not stripped:
            raise ValueError("influxdb token must not be empty")
        return stripped


class SensorSettings(BaseModel):
    """Configuration for one file-backed host sensor.

    Attributes:
        measurement: InfluxDB measurement name produced by the sensor.
        paths: Candidate files to read, tried in order until one exists.
        unit: Unit stored with the reading, for example `celsius` or `mhz`.
        divisor: Number used to scale the raw file value into the stored unit.
        description: Human-readable explanation of the configured sensor.
        tags: InfluxDB tags attached to readings from this sensor.
    """

    measurement: str = Field(min_length=1)
    paths: list[str] = Field(min_length=1)
    unit: str = Field(default="raw", min_length=1)
    divisor: float = Field(default=1.0, gt=0)
    description: str = ""
    tags: dict[str, str] = Field(default_factory=dict)

    @field_validator("paths", mode="before")
    @classmethod
    def ensure_list(cls, value: object) -> object:
        """Accept a single path string as shorthand for a one-item path list."""
        if isinstance(value, str):
            return [value]
        return value

    @field_validator("paths")
    @classmethod
    def validate_paths(cls, value: list[str]) -> list[str]:
        """Trim path strings and reject empty sensor paths."""
        cleaned = [path.strip() for path in value]
        if any(not path for path in cleaned):
            raise ValueError("sensor paths must not be empty")
        return cleaned

    @field_validator("measurement")
    @classmethod
    def validate_measurement(cls, measurement: str) -> str:
        """Trim and reject an empty InfluxDB measurement name."""
        stripped = measurement.strip()
        if not stripped:
            raise ValueError("sensor measurement must not be empty")
        return stripped


class RetentionSettings(BaseSettings):
    """Retention settings documented with the collector configuration."""

    days: int = Field(default=30, gt=0)


class Settings(BaseSettings):
    """Validated application configuration.

    `Settings` is the collector's runtime configuration contract. It combines code
    defaults, optional YAML values, and deployment environment overrides before any
    background collection work starts.
    """

    model_config = SettingsConfigDict(
        env_file=".env", env_file_encoding="utf-8", extra="ignore", populate_by_name=True
    )

    collector: CollectorSettings = Field(default_factory=CollectorSettings)
    influxdb: InfluxDBSettings = Field(default_factory=InfluxDBSettings)
    retention: RetentionSettings = Field(default_factory=RetentionSettings)
    sensors: dict[str, SensorSettings] = Field(default_factory=dict)

    @classmethod
    def from_yaml(cls, config_path: Path) -> "Settings":
        """Load and validate settings from a YAML file.

        Environment variables supported by `ENV_OVERRIDES` are applied after YAML so
        deployment values win over checked-in defaults.

        Args:
            config_path: Path to a YAML configuration file. Missing files are treated
                as an empty YAML mapping so code defaults still apply.

        Returns:
            A fully validated `Settings` instance.

        Raises:
            ValueError: If the YAML root is not a mapping.
            pydantic.ValidationError: If any configured value violates the settings
                schema, such as a missing InfluxDB token or empty sensor path.
        """
        if config_path.exists():
            with config_path.open(encoding="utf-8") as f:
                yaml_config = yaml.safe_load(f) or {}
        else:
            yaml_config = {}

        if not isinstance(yaml_config, dict):
            raise TypeError(f"Expected mapping in config file: {config_path}")

        yaml_config["sensors"] = _merged_sensor_settings(yaml_config.get("sensors"))
        _apply_env_overrides(yaml_config)
        return cls(**yaml_config)

    def get_sensor(self, sensor_name: str) -> SensorSettings:
        """Return typed settings for a configured sensor.

        Args:
            sensor_name: Sensor key from the `sensors` settings mapping.

        Returns:
            The validated sensor settings for `sensor_name`.

        Raises:
            KeyError: If the sensor is not configured.
        """
        return self.sensors[sensor_name]

    def get_sensor_paths(self, sensor_name: str) -> list[str]:
        """Return configured paths for a sensor, or an empty list when absent."""
        sensor = self.sensors.get(sensor_name)
        return sensor.paths if sensor else []


def _default_sensor_settings() -> dict[str, SensorSettings]:
    """Build the default CPU sensor map.

    Returns:
        New `SensorSettings` objects for the built-in temperature and frequency sensors.
    """
    return {
        CPU_TEMPERATURE_SENSOR: SensorSettings(
            measurement="cpu_temperature",
            paths=list(DEFAULT_TEMPERATURE_PATHS),
            unit="celsius",
            divisor=1000,
            description="CPU temperature in Celsius",
            tags={"sensor": "thermal_zone0"},
        ),
        CPU_FREQUENCY_SENSOR: SensorSettings(
            measurement="cpu_frequency",
            paths=list(DEFAULT_FREQUENCY_PATHS),
            unit="mhz",
            divisor=1000,
            description="CPU frequency in MHz",
            tags={"cpu": "cpu0"},
        ),
    }


def _merged_sensor_settings(configured_sensors: object) -> object:
    """Merge YAML sensor overrides with the built-in CPU sensor defaults.

    Known sensors, such as `cpu_temp`, inherit omitted fields from the default sensor
    definition. Unknown sensor mappings use their configuration key as the measurement
    name when it is omitted, preserving the previously accepted YAML form before
    Pydantic validates the complete settings model.

    Args:
        configured_sensors: Raw value from the YAML `sensors` key.

    Returns:
        A sensor mapping ready to pass into the `Settings` model, or the original
        non-mapping value so Pydantic can report a schema error.
    """
    if configured_sensors is None:
        return _default_sensor_settings()

    if not isinstance(configured_sensors, dict):
        return configured_sensors

    merged_sensors: dict[str, object] = _default_sensor_settings()
    for sensor_name, sensor_config in configured_sensors.items():
        default_settings = merged_sensors.get(sensor_name)
        if isinstance(sensor_config, dict) and isinstance(default_settings, SensorSettings):
            merged_config = default_settings.model_dump()
            merged_config.update(sensor_config)
            merged_sensors[sensor_name] = merged_config
        elif isinstance(sensor_config, dict):
            merged_config = dict(sensor_config)
            merged_config.setdefault("measurement", sensor_name)
            merged_sensors[sensor_name] = merged_config
        else:
            merged_sensors[sensor_name] = sensor_config
    return merged_sensors


def _apply_env_overrides(yaml_config: dict) -> None:
    """Apply supported environment variables to the raw YAML mapping.

    Args:
        yaml_config: Mutable settings mapping loaded from YAML.
    """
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
    """Load collector settings from the configured or default YAML path.

    Args:
        config_path: Optional explicit YAML path. When omitted, the collector uses the
            `config.yaml` file copied beside the package in the container image.

    Returns:
        A fully validated `Settings` instance.
    """
    if config_path:
        return Settings.from_yaml(Path(config_path))
    # Default to config.yaml in collector directory
    default_path = Path(__file__).resolve().parents[2] / "config.yaml"
    return Settings.from_yaml(default_path)
