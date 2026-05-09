from abc import ABC, abstractmethod
from typing import Protocol

from src.domain.entities import SensorReading


class SensorReader(Protocol):
    """Port for reading system sensors."""

    def read_cpu_temperature(self) -> SensorReading: ...
    def read_cpu_frequency(self) -> SensorReading: ...


class MetricsStorage(Protocol):
    """Port for storing metrics."""

    def write(self, reading: SensorReading) -> None: ...
    def write_batch(self, readings: list[SensorReading]) -> None: ...
