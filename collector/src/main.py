import logging
import sys
import json
from http.server import HTTPServer, BaseHTTPRequestHandler
from prometheus_client import Counter, Gauge, generate_latest
from threading import Thread

from src.config.settings import get_settings
from src.infrastructure.sensor_reader import HostSensorReader
from src.infrastructure.influxdb_writer import InfluxDBWriter
from src.application.collector_service import CollectorService

# Structured logging setup
logging.basicConfig(level=logging.INFO, format="%(message)s", stream=sys.stdout)
logger = logging.getLogger(__name__)


# Prometheus metrics
collection_errors = Counter("collector_errors_total", "Total collection errors", ["error_type"])

cpu_temperature = Gauge("cpu_temperature_celsius", "Current CPU temperature in Celsius")

cpu_frequency = Gauge("cpu_frequency_mhz", "Current CPU frequency in MHz")


class HealthCheckHandler(BaseHTTPRequestHandler):
    """HTTP handler for health check and metrics."""

    def do_GET(self) -> None:
        if self.path == "/health":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            response = {"status": "healthy", "version": "1.0.0"}
            self.wfile.write(json.dumps(response).encode())
        elif self.path == "/metrics":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.wfile.write(generate_latest())
        else:
            self.send_response(404)
        self.end_headers()

    def log_message(self, format, *args) -> None:
        pass  # Suppress HTTP logging


def start_http_server(port: int) -> None:
    """Start HTTP server for health checks and metrics."""
    server = HTTPServer(("0.0.0.0", port), HealthCheckHandler)
    logger.info(f"Started HTTP server on port {port}")
    server.serve_forever()


def main() -> None:
    """Main entry point."""
    logger.info("Starting Raspberry Pi Collector...")

    # Load settings
    settings = get_settings()

    # Configure logging level
    logging.getLogger().setLevel(settings.collector.log_level)

    # Validate InfluxDB token
    if not settings.influxdb.token:
        logger.error("INFLUXDB_TOKEN not set. Set it via environment variable.")
        sys.exit(1)

    # Start HTTP server for health checks
    http_thread = Thread(
        target=start_http_server, args=(settings.collector.metrics_port,), daemon=True
    )
    http_thread.start()

    # Initialize components
    temp_paths = settings.get_sensor_paths("cpu_temp")
    freq_paths = settings.get_sensor_paths("cpu_frequency")
    sensor_reader = HostSensorReader(temp_paths=temp_paths, freq_paths=freq_paths)

    try:
        with InfluxDBWriter(
            url=settings.influxdb.url,
            token=settings.influxdb.token,
            org=settings.influxdb.org,
            bucket=settings.influxdb.bucket,
            timeout_seconds=settings.influxdb.timeout_seconds,
        ) as storage:
            # Update metrics after each collection
            original_write = storage.write

            def tracked_write(reading):
                original_write(reading)
                if reading.name == "cpu_temperature":
                    cpu_temperature.set(reading.value)
                elif reading.name == "cpu_frequency":
                    cpu_frequency.set(reading.value)

            storage.write = tracked_write

            # Create and run collector
            collector = CollectorService(
                sensor_reader=sensor_reader, storage=storage, settings=settings
            )
            collector.start()

    except KeyboardInterrupt:
        logger.info("Shutting down...")
    except Exception as e:
        collection_errors.labels(error_type="startup").inc()
        logger.error(f"Fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
