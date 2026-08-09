from datetime import UTC, datetime
from typing import Any

import pytest

from src.domain.entities import SensorReading
from src.domain.errors import StorageWriteError
from src.infrastructure import influxdb_writer
from src.infrastructure.influxdb_writer import InfluxDBWriter


class FakePoint:
    def __init__(self, measurement_name: str) -> None:
        self.measurement_name = measurement_name
        self.fields: dict[str, float] = {}
        self.tags: dict[str, str] = {}
        self.timestamp: datetime | None = None

    def field(self, key: str, value: float) -> "FakePoint":
        self.fields[key] = value
        return self

    def tag(self, key: str, value: str) -> "FakePoint":
        self.tags[key] = value
        return self

    def time(self, timestamp: datetime) -> "FakePoint":
        self.timestamp = timestamp
        return self


class FakeWriteApi:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[dict[str, Any]] = []
        self.closed = False

    def write(self, **kwargs: Any) -> None:
        if self.error:
            raise self.error
        self.calls.append(kwargs)

    def close(self) -> None:
        self.closed = True


class FakeInfluxDBClient:
    def __init__(self, write_api: FakeWriteApi, **kwargs: Any) -> None:
        self.write_api_instance = write_api
        self.kwargs = kwargs
        self.write_options = None
        self.closed = False

    def write_api(self, write_options: Any) -> FakeWriteApi:
        self.write_options = write_options
        return self.write_api_instance

    def close(self) -> None:
        self.closed = True


def install_fake_client(
    monkeypatch: pytest.MonkeyPatch,
    write_api: FakeWriteApi,
) -> list[FakeInfluxDBClient]:
    clients: list[FakeInfluxDBClient] = []

    def client_factory(**kwargs: Any) -> FakeInfluxDBClient:
        client = FakeInfluxDBClient(write_api=write_api, **kwargs)
        clients.append(client)
        return client

    monkeypatch.setattr(influxdb_writer, "InfluxDBClient", client_factory)
    monkeypatch.setattr(influxdb_writer, "Point", FakePoint)
    return clients


def make_reading(name: str = "cpu_temperature") -> SensorReading:
    return SensorReading(
        name=name,
        value=42.5,
        unit="celsius",
        timestamp=datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC),
        tags={"sensor": "thermal_zone0"},
    )


def test_write_batch_constructs_influxdb_point(monkeypatch: pytest.MonkeyPatch) -> None:
    write_api = FakeWriteApi()
    clients = install_fake_client(monkeypatch, write_api)
    writer = InfluxDBWriter(
        url="http://influxdb:8086",
        token="token",
        org="test-org",
        bucket="test-bucket",
        timeout_seconds=3,
    )

    writer.write_batch([make_reading()])

    assert clients[0].kwargs == {
        "url": "http://influxdb:8086",
        "token": "token",
        "org": "test-org",
        "timeout": 3000,
    }
    assert write_api.calls[0]["bucket"] == "test-bucket"
    assert write_api.calls[0]["org"] == "test-org"
    point = write_api.calls[0]["record"][0]
    assert point.measurement_name == "cpu_temperature"
    assert point.fields == {"value": 42.5}
    assert point.tags == {"unit": "celsius", "sensor": "thermal_zone0"}
    assert point.timestamp == datetime(2026, 1, 1, 12, 0, 0, tzinfo=UTC)


def test_write_batch_constructs_points_for_all_readings(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    write_api = FakeWriteApi()
    install_fake_client(monkeypatch, write_api)
    writer = InfluxDBWriter(
        url="http://influxdb:8086",
        token="token",
        org="test-org",
        bucket="test-bucket",
    )

    writer.write_batch([make_reading("cpu_temperature"), make_reading("cpu_frequency")])

    records = write_api.calls[0]["record"]
    assert [point.measurement_name for point in records] == [
        "cpu_temperature",
        "cpu_frequency",
    ]


def test_write_batch_logs_and_wraps_failures(
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    write_api = FakeWriteApi(error=RuntimeError("network down"))
    install_fake_client(monkeypatch, write_api)
    writer = InfluxDBWriter(
        url="http://influxdb:8086",
        token="token",
        org="test-org",
        bucket="test-bucket",
    )

    with pytest.raises(StorageWriteError, match="network down"):
        writer.write_batch([make_reading()])

    assert "Failed to write batch to InfluxDB" in caplog.text
