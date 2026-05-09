import logging
import signal
import time
from typing import Optional

from src.config.settings import Settings
from src.domain.entities import SystemMetrics
from src.domain.interfaces import SensorReader, MetricsStorage

logger = logging.getLogger(__name__)


class CollectorService:
    """Orchestrates sensor reading and storage."""

    def __init__(self, sensor_reader: SensorReader, storage: MetricsStorage, settings: Settings):
        self._sensor_reader = sensor_reader
        self._storage = storage
        self._settings = settings
        self._running = False
        self._last_collection_time: Optional[float] = None

    def start(self) -> None:
        """Main collection loop."""
        logger.info(
            f"Starting collector with {self._settings.collector.interval_seconds}s interval"
        )
        self._running = True

        # Handle graceful shutdown
        signal.signal(signal.SIGTERM, self._handle_shutdown)
        signal.signal(signal.SIGINT, self._handle_shutdown)

        while self._running:
            try:
                self._collect_once()
            except Exception as e:
                logger.error(f"Collection failed: {e}", exc_info=True)

            time.sleep(self._settings.collector.interval_seconds)

        logger.info("Collector stopped")

    def _collect_once(self) -> None:
        """Single collection iteration."""
        start_time = time.perf_counter()

        cpu_temp = self._sensor_reader.read_cpu_temperature()
        cpu_freq = self._sensor_reader.read_cpu_frequency()

        self._storage.write(cpu_temp)
        self._storage.write(cpu_freq)

        duration_ms = (time.perf_counter() - start_time) * 1000
        self._last_collection_time = time.time()

        logger.info(
            f"Collected: temp={cpu_temp.value:.1f}°C, freq={cpu_freq.value:.0f}MHz "
            f"in {duration_ms:.1f}ms"
        )

    def _handle_shutdown(self, signum, frame) -> None:
        """Handle shutdown signals gracefully."""
        logger.info(f"Received signal {signum}, shutting down...")
        self._running = False

    def get_last_collection_time(self) -> Optional[float]:
        """Get timestamp of last successful collection."""
        return self._last_collection_time
