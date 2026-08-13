from pathlib import Path

from src.config.settings import SensorSettings
from src.infrastructure.sensor_reader import HostSensorReader


def write_sensor(path: Path, value: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")
    return str(path)


def make_sensor(
    measurement: str,
    paths: list[str],
    unit: str,
    divisor: float = 1000,
    tags: dict[str, str] | None = None,
) -> SensorSettings:
    return SensorSettings(
        measurement=measurement,
        paths=paths,
        unit=unit,
        divisor=divisor,
        tags=tags or {},
    )


def test_read_all_reads_every_configured_sensor(tmp_path: Path) -> None:
    temp_path = write_sensor(tmp_path / "thermal_zone0" / "temp", "42000\n")
    freq_path = write_sensor(tmp_path / "cpu0" / "scaling_cur_freq", "1500000\n")
    reader = HostSensorReader(
        {
            "cpu_temp": make_sensor(
                "cpu_temperature",
                [temp_path],
                "celsius",
                tags={"sensor": "thermal_zone0"},
            ),
            "cpu_frequency": make_sensor(
                "cpu_frequency",
                [freq_path],
                "mhz",
                tags={"cpu": "cpu0"},
            ),
        }
    )

    result = reader.read_all()

    assert [reading.name for reading in result.readings] == [
        "cpu_temperature",
        "cpu_frequency",
    ]
    assert [reading.value for reading in result.readings] == [42.0, 1500.0]
    assert [reading.unit for reading in result.readings] == ["celsius", "mhz"]
    assert result.readings[0].tags == {"sensor": "thermal_zone0"}
    assert result.readings[1].tags == {"cpu": "cpu0"}
    assert all(reading.timestamp.tzinfo is not None for reading in result.readings)
    assert result.failures == []


def test_read_all_uses_first_available_fallback_path(tmp_path: Path) -> None:
    fallback_path = write_sensor(tmp_path / "thermal_zone1" / "temp", "36000\n")
    reader = HostSensorReader(
        {
            "cpu_temp": make_sensor(
                "cpu_temperature",
                [str(tmp_path / "missing"), fallback_path],
                "celsius",
            )
        }
    )

    result = reader.read_all()

    assert [reading.value for reading in result.readings] == [36.0]
    assert result.failures == []


def test_read_all_preserves_valid_readings_and_records_sensor_failure(tmp_path: Path) -> None:
    freq_path = write_sensor(tmp_path / "cpu0" / "scaling_cur_freq", "1500000\n")
    reader = HostSensorReader(
        {
            "cpu_temp": make_sensor(
                "cpu_temperature",
                [str(tmp_path / "missing_temp")],
                "celsius",
            ),
            "cpu_frequency": make_sensor("cpu_frequency", [freq_path], "mhz"),
        }
    )

    result = reader.read_all()

    assert [reading.name for reading in result.readings] == ["cpu_frequency"]
    assert len(result.failures) == 1
    assert result.failures[0].sensor_name == "cpu_temp"
    assert result.failures[0].error_type == "FileNotFoundError"
    assert "None of the paths exist" in result.failures[0].message


def test_read_all_records_invalid_numeric_content(tmp_path: Path) -> None:
    temp_path = write_sensor(tmp_path / "thermal_zone0" / "temp", "not-a-number\n")
    reader = HostSensorReader({"cpu_temp": make_sensor("cpu_temperature", [temp_path], "celsius")})

    result = reader.read_all()

    assert result.readings == []
    assert result.failures[0].sensor_name == "cpu_temp"
    assert result.failures[0].error_type == "ValueError"


def test_read_all_uses_configured_measurement_unit_divisor_and_tags(tmp_path: Path) -> None:
    temp_path = write_sensor(tmp_path / "thermal_zone0" / "temp", "42000\n")
    reader = HostSensorReader(
        {
            "board_temp": make_sensor(
                "board_temperature",
                [temp_path],
                "fahrenheit_source",
                divisor=100,
                tags={"sensor": "custom-zone", "board": "pi"},
            )
        }
    )

    result = reader.read_all()

    assert result.readings[0].name == "board_temperature"
    assert result.readings[0].value == 420.0
    assert result.readings[0].unit == "fahrenheit_source"
    assert result.readings[0].tags == {"sensor": "custom-zone", "board": "pi"}
