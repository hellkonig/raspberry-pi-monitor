from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum


@dataclass(frozen=True)
class SensorReading:
    """Immutable domain entity representing a sensor reading."""

    name: str
    value: float
    unit: str
    timestamp: datetime
    tags: dict[str, str] | None = None

    def __post_init__(self) -> None:
        if self.tags is None:
            object.__setattr__(self, "tags", {})


@dataclass(frozen=True)
class SensorReadFailure:
    """Details about one configured sensor that could not be read."""

    sensor_name: str
    error_type: str
    message: str


@dataclass(frozen=True)
class SensorReadResult:
    """Readings and failures produced while polling configured sensors."""

    readings: list[SensorReading]
    failures: list[SensorReadFailure]


class CollectionStatus(StrEnum):
    """Outcome of one collection and storage cycle."""

    SUCCESS = "success"
    DEGRADED = "degraded"
    FAILED = "failed"


@dataclass(frozen=True)
class CollectionResult:
    """Summary of one completed collection cycle."""

    status: CollectionStatus
    readings_written: int
    sensor_failures: list[SensorReadFailure]
    storage_error: str | None = None
