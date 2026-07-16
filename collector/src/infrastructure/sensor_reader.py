import logging
from datetime import UTC, datetime
from pathlib import Path

from src.config.settings import SensorSettings
from src.domain.entities import SensorReading

logger = logging.getLogger(__name__)

DEFAULT_TEMPERATURE_PATHS = [
    "/sys/class/thermal/thermal_zone0/temp",
    "/sys/class/thermal/thermal_zone1/temp",
]
DEFAULT_FREQUENCY_PATHS = [
    "/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq",
    "/sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq",
]


class HostSensorReader:
    """Reads CPU metrics from /sys filesystem (host mounted)."""

    def __init__(
        self,
        temp_settings: SensorSettings | None = None,
        freq_settings: SensorSettings | None = None,
        temp_paths: list[str] | None = None,
        freq_paths: list[str] | None = None,
    ):
        self._temp_settings = temp_settings or SensorSettings(
            paths=temp_paths or DEFAULT_TEMPERATURE_PATHS,
            unit="celsius",
            divisor=1000,
            tags={"sensor": "thermal_zone0"},
        )
        self._freq_settings = freq_settings or SensorSettings(
            paths=freq_paths or DEFAULT_FREQUENCY_PATHS,
            unit="mhz",
            divisor=1000,
            tags={"cpu": "cpu0"},
        )

    def _read_file(self, paths: list[str]) -> str:
        """Try multiple paths until one works."""
        for path_str in paths:
            path = Path(path_str)
            try:
                if path.exists():
                    return path.read_text().strip()
            except (PermissionError, IOError) as e:
                logger.debug(f"Cannot read {path_str}: {e}")
        raise FileNotFoundError(f"None of the paths exist: {paths}")

    def read_cpu_temperature(self) -> SensorReading:
        """Read CPU temperature from thermal zone."""
        try:
            raw_value = float(self._read_file(self._temp_settings.paths))
            return SensorReading(
                name="cpu_temperature",
                value=raw_value / self._temp_settings.divisor,
                unit=self._temp_settings.unit,
                timestamp=datetime.now(UTC),
                tags=dict(self._temp_settings.tags),
            )
        except FileNotFoundError:
            logger.error(f"Temperature sensor not found. Tried: {self._temp_settings.paths}")
            raise
        except (ValueError, IOError) as e:
            logger.error(f"Failed to read temperature: {e}")
            raise

    def read_cpu_frequency(self) -> SensorReading:
        """Read CPU frequency from cpufreq."""
        try:
            raw_value = float(self._read_file(self._freq_settings.paths))
            return SensorReading(
                name="cpu_frequency",
                value=raw_value / self._freq_settings.divisor,
                unit=self._freq_settings.unit,
                timestamp=datetime.now(UTC),
                tags=dict(self._freq_settings.tags),
            )
        except FileNotFoundError:
            logger.error(f"Frequency sensor not found. Tried: {self._freq_settings.paths}")
            raise
        except (ValueError, IOError) as e:
            logger.error(f"Failed to read frequency: {e}")
            raise
