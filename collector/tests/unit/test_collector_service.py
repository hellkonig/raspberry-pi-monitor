from datetime import UTC, datetime

import pytest

from src.application import collector_service
from src.application.collector_service import CollectorService
from src.config.settings import Settings
from src.domain.entities import SensorReading


def make_reading(name: str, value: float, unit: str) -> SensorReading:
    return SensorReading(
        name=name, value=value, unit=unit, timestamp=datetime(2026, 1, 1, tzinfo=UTC)
    )


class FakeSensorReader:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.temperature = make_reading("cpu_temperature", 42.0, "celsius")
        self.frequency = make_reading("cpu_frequency", 1500.0, "mhz")

    def read_cpu_temperature(self) -> SensorReading:
        if self.error:
            raise self.error
        return self.temperature

    def read_cpu_frequency(self) -> SensorReading:
        return self.frequency


class FakeStorage:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.written: list[SensorReading] = []

    def write(self, reading: SensorReading) -> None:
        if self.error:
            raise self.error
        self.written.append(reading)

    def write_batch(self, readings: list[SensorReading]) -> None:
        self.written.extend(readings)


def make_settings() -> Settings:
    return Settings(collector={"interval_seconds": 1}, influxdb={"token": "token"})


def test_collect_once_writes_temperature_and_frequency(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(collector_service.time, "time", lambda: 1234.5)
    monkeypatch.setattr(collector_service.time, "perf_counter", lambda: 10.0)
    sensor_reader = FakeSensorReader()
    storage = FakeStorage()
    service = CollectorService(
        sensor_reader=sensor_reader, storage=storage, settings=make_settings()
    )

    service._collect_once()

    assert storage.written == [sensor_reader.temperature, sensor_reader.frequency]
    assert service.get_last_collection_time() == 1234.5


def test_collect_once_propagates_sensor_failures() -> None:
    storage = FakeStorage()
    service = CollectorService(
        sensor_reader=FakeSensorReader(error=FileNotFoundError("missing sensor")),
        storage=storage,
        settings=make_settings(),
    )

    with pytest.raises(FileNotFoundError, match="missing sensor"):
        service._collect_once()

    assert storage.written == []
    assert service.get_last_collection_time() is None


def test_collect_once_propagates_storage_failures() -> None:
    service = CollectorService(
        sensor_reader=FakeSensorReader(),
        storage=FakeStorage(error=RuntimeError("write failed")),
        settings=make_settings(),
    )

    with pytest.raises(RuntimeError, match="write failed"):
        service._collect_once()

    assert service.get_last_collection_time() is None
