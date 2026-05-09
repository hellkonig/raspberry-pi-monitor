from dataclasses import dataclass
from datetime import datetime
from typing import Optional


@dataclass(frozen=True)
class SensorReading:
    """Immutable domain entity representing a sensor reading."""

    name: str
    value: float
    unit: str
    timestamp: datetime
    tags: Optional[dict[str, str]] = None

    def __post_init__(self) -> None:
        if self.tags is None:
            object.__setattr__(self, "tags", {})


@dataclass
class SystemMetrics:
    """Aggregate of all system metrics at a point in time."""

    cpu_temperature: SensorReading
    cpu_frequency: SensorReading
    collected_at: datetime
