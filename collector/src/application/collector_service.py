import logging
import signal
import time

from src.config.settings import Settings
from src.domain.entities import CollectionResult, CollectionStatus
from src.domain.errors import StorageWriteError
from src.domain.ports import MetricsStorage, SensorSource

logger = logging.getLogger(__name__)


class CollectorService:
    """Orchestrates sensor reading and storage."""

    def __init__(self, sensor_source: SensorSource, storage: MetricsStorage, settings: Settings):
        """Initialize collection orchestration with its external dependencies.

        Args:
            sensor_source: Source that polls all configured sensors.
            storage: Destination for collection-cycle reading batches.
            settings: Validated runtime configuration for the collector loop.
        """
        self._sensor_source = sensor_source
        self._storage = storage
        self._settings = settings
        self._running = False
        self._last_collection_time: float | None = None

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
            except Exception:
                logger.exception("Collection failed")

            time.sleep(self._settings.collector.interval_seconds)

        logger.info("Collector stopped")

    def _collect_once(self) -> CollectionResult:
        """Collect and store one batch of available sensor readings."""
        start_time = time.perf_counter()
        sensor_result = self._sensor_source.read_all()

        if not sensor_result.readings:
            result = CollectionResult(
                status=CollectionStatus.FAILED,
                readings_written=0,
                sensor_failures=sensor_result.failures,
            )
            self._log_result(result, start_time)
            return result

        try:
            self._storage.write_batch(sensor_result.readings)
        except StorageWriteError as error:
            result = CollectionResult(
                status=CollectionStatus.FAILED,
                readings_written=0,
                sensor_failures=sensor_result.failures,
                storage_error=str(error),
            )
            self._log_result(result, start_time)
            return result

        self._last_collection_time = time.time()
        status = CollectionStatus.DEGRADED if sensor_result.failures else CollectionStatus.SUCCESS
        result = CollectionResult(
            status=status,
            readings_written=len(sensor_result.readings),
            sensor_failures=sensor_result.failures,
        )
        self._log_result(result, start_time)
        return result

    def _log_result(self, result: CollectionResult, start_time: float) -> None:
        """Log an explicit summary for a completed collection cycle."""
        duration_ms = (time.perf_counter() - start_time) * 1000
        logger.info(
            "Collection completed: status=%s readings_written=%d "
            "sensor_failures=%d duration_ms=%.1f",
            result.status,
            result.readings_written,
            len(result.sensor_failures),
            duration_ms,
        )

    def _handle_shutdown(self, signum, frame) -> None:
        """Handle shutdown signals gracefully."""
        logger.info(f"Received signal {signum}, shutting down...")
        self._running = False

    def get_last_collection_time(self) -> float | None:
        """Get timestamp of last successful collection."""
        return self._last_collection_time
