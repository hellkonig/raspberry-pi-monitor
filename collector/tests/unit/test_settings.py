from pathlib import Path

import pytest

from src.config.settings import Settings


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


def test_from_yaml_missing_file_returns_defaults(tmp_path: Path) -> None:
    settings = Settings.from_yaml(tmp_path / "missing.yaml")

    assert settings.collector.interval_seconds == 10
    assert settings.collector.log_level == "INFO"
    assert settings.collector.metrics_port == 5000
    assert settings.influxdb.url == "http://influxdb:8086"
    assert settings.influxdb.token is None
    assert settings.retention.days == 30
    assert settings.sensors == {}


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
    assert settings.get_sensor_paths("cpu_temp") == ["/tmp/temp0", "/tmp/temp1"]


def test_from_yaml_converts_single_sensor_path_to_list(tmp_path: Path) -> None:
    config_path = tmp_path / "config.yaml"
    config_path.write_text(
        """
sensors:
  cpu_temp:
    paths: /tmp/temp0
""",
        encoding="utf-8",
    )

    settings = Settings.from_yaml(config_path)

    assert settings.get_sensor_paths("cpu_temp") == ["/tmp/temp0"]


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


def test_get_sensor_paths_returns_empty_list_for_missing_sensor(tmp_path: Path) -> None:
    settings = Settings.from_yaml(tmp_path / "missing.yaml")

    assert settings.get_sensor_paths("missing") == []
