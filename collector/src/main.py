import logging
import sys

from prometheus_client import Counter, Gauge, generate_latest
from pydantic import ValidationError

from src.application.collector_service import CollectorService
from src.config.settings import get_settings
from src.domain.entities import SensorReading
from src.infrastructure.http_server import CollectorHttpServer
from src.infrastructure.influxdb_writer import InfluxDBWriter
from src.infrastructure.sensor_reader import HostSensorReader

# Structured logging setup
logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
logger = logging.getLogger(__name__)

# Prometheus metrics
collection_errors = Counter("collector_errors_total", "Total collection errors", ["error_type"])

cpu_temperature = Gauge("cpu_temperature_celsius", "Current CPU temperature in Celsius")

cpu_frequency = Gauge("cpu_frequency_mhz", "Current CPU frequency in MHz")


def main() -> None:
    """Main entry point."""
    logger.info("Starting Raspberry Pi Collector...")

    try:
        settings = get_settings()
    except (ValidationError, ValueError) as e:
        logger.error(f"Invalid collector configuration: {e}")
        sys.exit(1)

    # Configure logging level
    logging.getLogger().setLevel(settings.collector.log_level)

    http_server = CollectorHttpServer(settings.collector.metrics_port, generate_latest)
    sensor_source = HostSensorReader(settings.sensors)

    try:
        http_server.start()
        with InfluxDBWriter(
            url=settings.influxdb.url,
            token=settings.influxdb.token,
            org=settings.influxdb.org,
            bucket=settings.influxdb.bucket,
            timeout_seconds=settings.influxdb.timeout_seconds,
        ) as storage:
            # Update metrics after each collection
            original_write_batch = storage.write_batch

            def tracked_write_batch(readings: list[SensorReading]) -> None:
                original_write_batch(readings)
                for reading in readings:
                    if reading.name == "cpu_temperature":
                        cpu_temperature.set(reading.value)
                    elif reading.name == "cpu_frequency":
                        cpu_frequency.set(reading.value)

            storage.write_batch = tracked_write_batch

            # Create and run collector
            collector = CollectorService(
                sensor_source=sensor_source,
                storage=storage,
                settings=settings,
            )
            collector.start()

    except KeyboardInterrupt:
        logger.info("Shutting down...")
    except Exception:
        collection_errors.labels(error_type="startup").inc()
        logger.exception("Fatal error")
        sys.exit(1)
    finally:
        http_server.stop()


if __name__ == "__main__":
    main()
