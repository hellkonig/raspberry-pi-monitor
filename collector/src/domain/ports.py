from typing import Protocol

from src.domain.entities import SensorReading, SensorReadResult


class SensorSource(Protocol):
    """Port for reading all configured sensors."""

    def read_all(self) -> SensorReadResult:
        """Read all configured sensors without discarding partial results.

        Returns:
            Successful readings and contextual failures from the same polling attempt.
        """
        ...


class MetricsStorage(Protocol):
    """Port for storing metrics."""

    def write_batch(self, readings: list[SensorReading]) -> None:
        """Persist the available readings from one collection cycle.

        Args:
            readings: Non-empty collection-cycle readings to persist together.
        """
        ...
