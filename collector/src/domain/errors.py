class SensorReadError(Exception):
    """A configured sensor could not produce a valid reading."""

    def __init__(self, sensor_name: str, cause: Exception) -> None:
        """Initialize an error with sensor and underlying failure context.

        Args:
            sensor_name: Configuration key identifying the failed sensor.
            cause: Original filesystem or value-conversion exception.
        """
        self.sensor_name = sensor_name
        self.error_type = type(cause).__name__
        super().__init__(str(cause))


class StorageWriteError(Exception):
    """A metrics storage adapter could not persist a collection batch."""
