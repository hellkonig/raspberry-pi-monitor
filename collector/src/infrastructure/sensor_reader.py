import logging
from datetime import UTC, datetime
from pathlib import Path

from src.config.settings import SensorSettings
from src.domain.entities import SensorReadFailure, SensorReading, SensorReadResult
from src.domain.errors import SensorReadError

logger = logging.getLogger(__name__)


class HostSensorReader:
    """Reads configured file-backed metrics from the host filesystem."""

    def __init__(self, sensors: dict[str, SensorSettings]):
        """Initialize the file-backed host sensor reader.

        Args:
            sensors: Validated settings keyed by configured sensor name.
        """
        self._sensors = sensors

    def _read_file(self, paths: list[str]) -> str:
        """Read the first available file from a fallback path list.

        Args:
            paths: Candidate filesystem paths, tried in order.

        Returns:
            Trimmed file contents from the first readable existing path.

        Raises:
            FileNotFoundError: If none of the configured paths exist.
        """
        for path_str in paths:
            path = Path(path_str)
            try:
                if path.exists():
                    return path.read_text().strip()
            except OSError as e:
                logger.debug(f"Cannot read {path_str}: {e}")
        raise FileNotFoundError(f"None of the paths exist: {paths}")

    def _read_sensor(self, sensor_name: str, settings: SensorSettings) -> SensorReading:
        """Read and scale one configured file-backed sensor.

        Args:
            sensor_name: Configuration key identifying the sensor.
            settings: Validated settings for the sensor.

        Returns:
            A reading with the configured measurement, unit, and tags.

        Raises:
            SensorReadError: If no path can be read or its content is not numeric.
        """
        try:
            raw_value = float(self._read_file(settings.paths))
            return SensorReading(
                name=settings.measurement,
                value=raw_value / settings.divisor,
                unit=settings.unit,
                timestamp=datetime.now(UTC),
                tags=dict(settings.tags),
            )
        except (OSError, ValueError) as error:
            raise SensorReadError(sensor_name, error) from error

    def read_all(self) -> SensorReadResult:
        """Read every configured sensor while preserving successful readings.

        Individual sensor failures are captured in the result so they do not prevent
        other configured sensors from producing readings.

        Returns:
            Successful readings and contextual failures from this polling attempt.
        """
        readings: list[SensorReading] = []
        failures: list[SensorReadFailure] = []

        for sensor_name, settings in self._sensors.items():
            try:
                readings.append(self._read_sensor(sensor_name, settings))
            except SensorReadError as error:
                failure = SensorReadFailure(
                    sensor_name=error.sensor_name,
                    error_type=error.error_type,
                    message=str(error),
                )
                failures.append(failure)
                logger.error(
                    "Sensor read failed: sensor=%s error_type=%s error=%s",
                    failure.sensor_name,
                    failure.error_type,
                    failure.message,
                )

        return SensorReadResult(readings=readings, failures=failures)
