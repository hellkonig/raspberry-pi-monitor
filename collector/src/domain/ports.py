from typing import Protocol

from src.domain.entities import SensorReading, SensorReadResult


class SensorSource(Protocol):
    """Port for reading all configured sensors."""

    def read_all(self) -> SensorReadResult: ...


class MetricsStorage(Protocol):
    """Port for storing metrics."""

    def write_batch(self, readings: list[SensorReading]) -> None: ...
