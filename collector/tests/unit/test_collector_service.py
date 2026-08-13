from datetime import UTC, datetime

import pytest

from src.application import collector_service
from src.application.collector_service import CollectorService
from src.config.settings import Settings
from src.domain.entities import (
    CollectionStatus,
    SensorReadFailure,
    SensorReading,
    SensorReadResult,
)
from src.domain.errors import StorageWriteError


def make_reading(name: str, value: float, unit: str) -> SensorReading:
    return SensorReading(
        name=name, value=value, unit=unit, timestamp=datetime(2026, 1, 1, tzinfo=UTC)
    )


class FakeSensorSource:
    def __init__(self, result: SensorReadResult) -> None:
        self.result = result

    def read_all(self) -> SensorReadResult:
        return self.result


class FakeStorage:
    def __init__(self, error: StorageWriteError | None = None) -> None:
        self.error = error
        self.batches: list[list[SensorReading]] = []

    def write_batch(self, readings: list[SensorReading]) -> None:
        if self.error:
            raise self.error
        self.batches.append(readings)


def make_settings() -> Settings:
    return Settings(collector={"interval_seconds": 1}, influxdb={"token": "token"})


def make_failure(sensor_name: str = "cpu_temp") -> SensorReadFailure:
    return SensorReadFailure(
        sensor_name=sensor_name,
        error_type="FileNotFoundError",
        message="missing sensor",
    )


def make_service(
    sensor_result: SensorReadResult,
    storage: FakeStorage,
) -> CollectorService:
    return CollectorService(
        sensor_source=FakeSensorSource(sensor_result),
        storage=storage,
        settings=make_settings(),
    )


def test_collect_once_writes_one_successful_batch(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(collector_service.time, "time", lambda: 1234.5)
    monkeypatch.setattr(collector_service.time, "perf_counter", lambda: 10.0)
    readings = [
        make_reading("cpu_temperature", 42.0, "celsius"),
        make_reading("cpu_frequency", 1500.0, "mhz"),
    ]
    storage = FakeStorage()
    service = make_service(SensorReadResult(readings=readings, failures=[]), storage)

    result = service._collect_once()

    assert result.status is CollectionStatus.SUCCESS
    assert result.readings_written == 2
    assert result.sensor_failures == []
    assert storage.batches == [readings]
    assert service.get_last_collection_time() == 1234.5


def test_collect_once_preserves_readings_when_one_sensor_fails(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(collector_service.time, "time", lambda: 1234.5)
    reading = make_reading("cpu_frequency", 1500.0, "mhz")
    failure = make_failure()
    storage = FakeStorage()
    service = make_service(
        SensorReadResult(readings=[reading], failures=[failure]),
        storage,
    )

    result = service._collect_once()

    assert result.status is CollectionStatus.DEGRADED
    assert result.readings_written == 1
    assert result.sensor_failures == [failure]
    assert storage.batches == [[reading]]
    assert service.get_last_collection_time() == 1234.5


def test_collect_once_does_not_write_an_empty_batch() -> None:
    failure = make_failure()
    storage = FakeStorage()
    service = make_service(
        SensorReadResult(readings=[], failures=[failure]),
        storage,
    )

    result = service._collect_once()

    assert result.status is CollectionStatus.FAILED
    assert result.readings_written == 0
    assert result.sensor_failures == [failure]
    assert storage.batches == []
    assert service.get_last_collection_time() is None


def test_collect_once_returns_failed_when_storage_write_fails() -> None:
    storage = FakeStorage(error=StorageWriteError("write failed"))
    service = make_service(
        SensorReadResult(
            readings=[make_reading("cpu_temperature", 42.0, "celsius")],
            failures=[],
        ),
        storage,
    )

    result = service._collect_once()

    assert result.status is CollectionStatus.FAILED
    assert result.readings_written == 0
    assert result.storage_error == "write failed"
    assert service.get_last_collection_time() is None
