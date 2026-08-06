from pathlib import Path

import pytest
from pydantic import ValidationError

from src.config.settings import SensorSettings, Settings

ENV_NAMES = [
    "COLLECTOR_INTERVAL",
    "COLLECTOR_LOG_LEVEL",
    "COLLECTOR_METRICS_PORT",
    "INFLUXDB_URL",
    "INFLUXDB_ORG",
    "INFLUXDB_BUCKET",
    "INFLUXDB_TOKEN",
    "INFLUXDB_TIMEOUT",
]


@pytest.fixture(autouse=True)
def clear_settings_env(monkeypatch: pytest.MonkeyPatch) -> None:
    for env_name in ENV_NAMES:
        monkeypatch.delenv(env_name, raising=False)


def test_from_yaml_missing_file_returns_defaults(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INFLUXDB_TOKEN", "env-token")

    settings = Settings.from_yaml(tmp_path / "missing.yaml")

    assert settings.collector.interval_seconds == 10
    assert settings.collector.log_level == "INFO"
    assert settings.collector.metrics_port == 5000
    assert settings.influxdb.url == "http://influxdb:8086"
    assert settings.influxdb.token == "env-token"
    assert settings.retention.days == 30
    assert settings.get_sensor_paths("cpu_temp") == [
        "/sys/class/thermal/thermal_zone0/temp",
        "/sys/class/thermal/thermal_zone1/temp",
    ]
    assert settings.get_sensor("cpu_temp").measurement == "cpu_temperature"
    assert settings.get_sensor("cpu_frequency").measurement == "cpu_frequency"
    assert settings.get_sensor("cpu_temp").tags == {"sensor": "thermal_zone0"}


def test_from_yaml_loads_config_values(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
collector:
  interval_seconds: 15
  log_level: DEBUG
  metrics_port: 5050
influxdb:
  url: http://example.invalid:8086
  org: test-org
  bucket: test-bucket
  token: yaml-token
  timeout_seconds: 3
retention:
  days: 14
sensors:
  cpu_temp:
    measurement: board_temperature
    paths:
      - /tmp/temp0
      - /tmp/temp1
    unit: celsius
    divisor: 1000
    description: CPU temperature
""",
        encoding="utf-8",
    )

    settings = Settings.from_yaml(config_path)

    assert settings.collector.interval_seconds == 15
    assert settings.collector.log_level == "DEBUG"
    assert settings.collector.metrics_port == 5050
    assert settings.influxdb.url == "http://example.invalid:8086"
    assert settings.influxdb.org == "test-org"
    assert settings.influxdb.bucket == "test-bucket"
    assert settings.influxdb.token == "yaml-token"
    assert settings.influxdb.timeout_seconds == 3
    assert settings.retention.days == 14
    assert isinstance(settings.get_sensor("cpu_temp"), SensorSettings)
    assert settings.get_sensor("cpu_temp").measurement == "board_temperature"
    assert settings.get_sensor_paths("cpu_temp") == ["/tmp/temp0", "/tmp/temp1"]
    assert settings.get_sensor("cpu_temp").unit == "celsius"
    assert settings.get_sensor("cpu_temp").divisor == 1000


def test_from_yaml_converts_single_path_and_inherits_known_sensor_defaults(
    tmp_path: Path,
) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
sensors:
  cpu_temp:
    paths: /tmp/temp0
influxdb:
  token: yaml-token
""",
        encoding="utf-8",
    )

    settings = Settings.from_yaml(config_path)

    assert settings.get_sensor_paths("cpu_temp") == ["/tmp/temp0"]
    assert settings.get_sensor("cpu_temp").measurement == "cpu_temperature"
    assert settings.get_sensor("cpu_temp").tags == {"sensor": "thermal_zone0"}


def test_from_yaml_defaults_custom_sensor_measurement_to_sensor_key(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
sensors:
  board_temp:
    paths: /tmp/board-temp
    unit: celsius
influxdb:
  token: yaml-token
""",
        encoding="utf-8",
    )

    settings = Settings.from_yaml(config_path)

    assert settings.get_sensor("board_temp").measurement == "board_temp"


def test_environment_overrides_yaml_values(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("COLLECTOR_INTERVAL", "2")
    monkeypatch.setenv("COLLECTOR_LOG_LEVEL", "WARNING")
    monkeypatch.setenv("COLLECTOR_METRICS_PORT", "9090")
    monkeypatch.setenv("INFLUXDB_URL", "http://env-influxdb:8086")
    monkeypatch.setenv("INFLUXDB_ORG", "env-org")
    monkeypatch.setenv("INFLUXDB_BUCKET", "env-bucket")
    monkeypatch.setenv("INFLUXDB_TOKEN", "env-token")
    monkeypatch.setenv("INFLUXDB_TIMEOUT", "7")
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
collector:
  interval_seconds: 15
  log_level: DEBUG
  metrics_port: 5050
influxdb:
  url: http://yaml-influxdb:8086
  org: yaml-org
  bucket: yaml-bucket
  token: yaml-token
  timeout_seconds: 3
""",
        encoding="utf-8",
    )

    settings = Settings.from_yaml(config_path)

    assert settings.collector.interval_seconds == 2
    assert settings.collector.log_level == "WARNING"
    assert settings.collector.metrics_port == 9090
    assert settings.influxdb.url == "http://env-influxdb:8086"
    assert settings.influxdb.org == "env-org"
    assert settings.influxdb.bucket == "env-bucket"
    assert settings.influxdb.token == "env-token"
    assert settings.influxdb.timeout_seconds == 7


def test_get_sensor_paths_returns_empty_list_for_missing_sensor(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("INFLUXDB_TOKEN", "env-token")

    settings = Settings.from_yaml(tmp_path / "missing.yaml")

    assert settings.get_sensor_paths("missing") == []


@pytest.mark.parametrize(
    ("yaml_content", "error_match"),
    [
        ("collector:\n  interval_seconds: 0\ninfluxdb:\n  token: token\n", "greater than 0"),
        (
            "collector:\n  metrics_port: 70000\ninfluxdb:\n  token: token\n",
            "less than or equal to 65535",
        ),
        (
            "collector:\n  log_level: VERBOSE\ninfluxdb:\n  token: token\n",
            "unsupported log_level 'VERBOSE'",
        ),
        (
            "influxdb:\n  token: token\n  timeout_seconds: 0\n",
            "greater than 0",
        ),
        (
            "influxdb:\n  token: token\nsensors:\n  cpu_temp:\n    paths: []\n",
            "List should have at least 1 item",
        ),
        (
            "influxdb:\n  token: token\nsensors:\n  cpu_temp:\n    paths: ['']\n",
            "sensor paths must not be empty",
        ),
        (
            "influxdb:\n  token: token\nsensors:\n  cpu_temp:\n    divisor: 0\n",
            "greater than 0",
        ),
        (
            "influxdb:\n  token: token\nsensors:\n  cpu_temp:\n    measurement: '   '\n",
            "sensor measurement must not be empty",
        ),
        ("influxdb:\n  token: '   '\n", "influxdb token must not be empty"),
    ],
)
def test_from_yaml_rejects_invalid_values(
    tmp_path: Path, yaml_content: str, error_match: str
) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(yaml_content, encoding="utf-8")

    with pytest.raises(ValidationError, match=error_match):
        Settings.from_yaml(config_path)


def test_from_yaml_requires_influxdb_token(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text("collector:\n  interval_seconds: 10\n", encoding="utf-8")

    with pytest.raises(ValidationError, match="INFLUXDB_TOKEN"):
        Settings.from_yaml(config_path)
