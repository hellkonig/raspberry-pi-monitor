import logging
from datetime import datetime
from pathlib import Path
from typing import List, Optional

from src.domain.entities import SensorReading

logger = logging.getLogger(__name__)


class HostSensorReader:
    """Reads CPU metrics from /sys filesystem (host mounted)."""

    def __init__(
        self, temp_paths: Optional[List[str]] = None, freq_paths: Optional[List[str]] = None
    ):
        self._temp_paths = temp_paths or ["/sys/class/thermal/thermal_zone0/temp"]
        self._freq_paths = freq_paths or ["/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"]

    def _read_file(self, paths: List[str]) -> str:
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
            raw_value = int(self._read_file(self._temp_paths))
            value = raw_value / 1000  # Convert m°C to °C
            return SensorReading(
                name="cpu_temperature",
                value=value,
                unit="celsius",
                timestamp=datetime.utcnow(),
                tags={"sensor": "thermal_zone0"},
            )
        except FileNotFoundError:
            logger.error(f"Temperature sensor not found. Tried: {self._temp_paths}")
            raise
        except (ValueError, IOError) as e:
            logger.error(f"Failed to read temperature: {e}")
            raise

    def read_cpu_frequency(self) -> SensorReading:
        """Read CPU frequency from cpufreq."""
        try:
            raw_value = int(self._read_file(self._freq_paths))
            value = raw_value / 1000  # Convert kHz to MHz
            return SensorReading(
                name="cpu_frequency",
                value=value,
                unit="mhz",
                timestamp=datetime.utcnow(),
                tags={"cpu": "cpu0"},
            )
        except FileNotFoundError:
            logger.error(f"Frequency sensor not found. Tried: {self._freq_paths}")
            raise
        except (ValueError, IOError) as e:
            logger.error(f"Failed to read frequency: {e}")
            raise
