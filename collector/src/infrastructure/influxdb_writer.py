import logging
from datetime import datetime

from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

from src.domain.entities import SensorReading
from src.domain.interfaces import MetricsStorage

logger = logging.getLogger(__name__)


class InfluxDBWriter(MetricsStorage):
    """Writes sensor readings to InfluxDB."""

    def __init__(self, url: str, token: str, org: str, bucket: str, timeout_seconds: int = 10):
        self._client = InfluxDBClient(url=url, token=token, org=org, timeout=timeout_seconds * 1000)
        self._write_api = self._client.write_api(write_options=SYNCHRONOUS)
        self._org = org
        self._bucket = bucket
        logger.info(f"Initialized InfluxDB writer: {url}, bucket={bucket}, org={org}")

    def write(self, reading: SensorReading) -> None:
        """Write a single sensor reading to InfluxDB."""
        try:
            point = (
                Point(measurement_name=reading.name)
                .field("value", reading.value)
                .tag("unit", reading.unit)
                .time(reading.timestamp)
            )
            if reading.tags:
                for key, value in reading.tags.items():
                    point = point.tag(key, value)

            self._write_api.write(bucket=self._bucket, org=self._org, record=point)
            logger.debug(f"Wrote {reading.name}={reading.value} {reading.unit}")
        except Exception as e:
            logger.error(f"Failed to write {reading.name} to InfluxDB: {e}")
            raise

    def write_batch(self, readings: list[SensorReading]) -> None:
        """Write multiple sensor readings to InfluxDB."""
        try:
            points = []
            for reading in readings:
                point = (
                    Point(measurement_name=reading.name)
                    .field("value", reading.value)
                    .tag("unit", reading.unit)
                    .time(reading.timestamp)
                )
                if reading.tags:
                    for key, value in reading.tags.items():
                        point = point.tag(key, value)
                points.append(point)

            self._write_api.write(bucket=self._bucket, org=self._org, record=points)
            logger.debug(f"Wrote batch of {len(readings)} readings")
        except Exception as e:
            logger.error(f"Failed to write batch to InfluxDB: {e}")
            raise

    def close(self) -> None:
        """Close the InfluxDB client."""
        self._write_api.close()
        self._client.close()
        logger.info("Closed InfluxDB connection")

    def __enter__(self) -> "InfluxDBWriter":
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self.close()
