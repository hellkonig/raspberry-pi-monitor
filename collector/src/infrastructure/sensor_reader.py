import logging
from datetime import UTC, datetime
from pathlib import Path

from src.config.settings import SensorSettings
from src.domain.entities import SensorReading

logger = logging.getLogger(__name__)


class HostSensorReader:
    """Reads configured CPU metrics from the host `/sys` filesystem."""

    def __init__(self, temp_settings: SensorSettings, freq_settings: SensorSettings):
        """Initialize the file-backed CPU sensor reader.

        Args:
            temp_settings: Validated configuration for the CPU temperature sensor.
            freq_settings: Validated configuration for the CPU frequency sensor.
        """
        self._temp_settings = temp_settings
        self._freq_settings = freq_settings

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

    def read_cpu_temperature(self) -> SensorReading:
        """Read and scale the configured CPU temperature sensor value.

        Returns:
            A reading with the configured temperature measurement, unit, and tags.

        Raises:
            FileNotFoundError: If no configured temperature path exists.
            ValueError: If the sensor file content is not numeric.
            OSError: If the sensor file cannot be read.
        """
        try:
            raw_value = float(self._read_file(self._temp_settings.paths))
            return SensorReading(
                name=self._temp_settings.measurement,
                value=raw_value / self._temp_settings.divisor,
                unit=self._temp_settings.unit,
                timestamp=datetime.now(UTC),
                tags=dict(self._temp_settings.tags),
            )
        except FileNotFoundError:
            logger.error(f"Temperature sensor not found. Tried: {self._temp_settings.paths}")
            raise
        except (OSError, ValueError) as e:
            logger.error(f"Failed to read temperature: {e}")
            raise

    def read_cpu_frequency(self) -> SensorReading:
        """Read and scale the configured CPU frequency sensor value.

        Returns:
            A reading with the configured frequency measurement, unit, and tags.

        Raises:
            FileNotFoundError: If no configured frequency path exists.
            ValueError: If the sensor file content is not numeric.
            OSError: If the sensor file cannot be read.
        """
        try:
            raw_value = float(self._read_file(self._freq_settings.paths))
            return SensorReading(
                name=self._freq_settings.measurement,
                value=raw_value / self._freq_settings.divisor,
                unit=self._freq_settings.unit,
                timestamp=datetime.now(UTC),
                tags=dict(self._freq_settings.tags),
            )
        except FileNotFoundError:
            logger.error(f"Frequency sensor not found. Tried: {self._freq_settings.paths}")
            raise
        except (OSError, ValueError) as e:
            logger.error(f"Failed to read frequency: {e}")
            raise
