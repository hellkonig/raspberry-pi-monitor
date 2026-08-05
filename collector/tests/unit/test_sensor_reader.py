from pathlib import Path

import pytest

from src.config.settings import SensorSettings
from src.infrastructure.sensor_reader import HostSensorReader


def write_sensor(path: Path, value: str) -> str:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(value, encoding="utf-8")
    return str(path)


def make_temp_settings(paths: list[str]) -> SensorSettings:
    return SensorSettings(
        measurement="cpu_temperature",
        paths=paths,
        unit="celsius",
        divisor=1000,
        tags={"sensor": "thermal_zone0"},
    )


def make_freq_settings(paths: list[str]) -> SensorSettings:
    return SensorSettings(
        measurement="cpu_frequency",
        paths=paths,
        unit="mhz",
        divisor=1000,
        tags={"cpu": "cpu0"},
    )


def test_temperature_reads_first_available_path(tmp_path: Path) -> None:
    first_path = write_sensor(tmp_path / "thermal_zone0" / "temp", "42000\n")
    second_path = write_sensor(tmp_path / "thermal_zone1" / "temp", "99000\n")

    reader = HostSensorReader(
        temp_settings=make_temp_settings([first_path, second_path]),
        freq_settings=make_freq_settings([str(tmp_path / "unused_freq")]),
    )

    reading = reader.read_cpu_temperature()

    assert reading.name == "cpu_temperature"
    assert reading.value == 42.0
    assert reading.unit == "celsius"
    assert reading.tags == {"sensor": "thermal_zone0"}


def test_temperature_falls_back_to_later_path(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing" / "temp"
    fallback_path = write_sensor(tmp_path / "thermal_zone1" / "temp", "36000\n")

    reader = HostSensorReader(
        temp_settings=make_temp_settings([str(missing_path), fallback_path]),
        freq_settings=make_freq_settings([str(tmp_path / "unused_freq")]),
    )

    reading = reader.read_cpu_temperature()

    assert reading.value == 36.0


def test_temperature_raises_when_no_path_exists(tmp_path: Path) -> None:
    reader = HostSensorReader(
        temp_settings=make_temp_settings([str(tmp_path / "missing" / "temp")]),
        freq_settings=make_freq_settings([str(tmp_path / "unused_freq")]),
    )

    with pytest.raises(FileNotFoundError, match="None of the paths exist"):
        reader.read_cpu_temperature()


def test_temperature_raises_for_invalid_numeric_content(tmp_path: Path) -> None:
    temp_path = write_sensor(tmp_path / "thermal_zone0" / "temp", "not-a-number\n")
    reader = HostSensorReader(
        temp_settings=make_temp_settings([temp_path]),
        freq_settings=make_freq_settings([str(tmp_path / "unused_freq")]),
    )

    with pytest.raises(ValueError):
        reader.read_cpu_temperature()


def test_frequency_uses_current_name_unit_divisor_and_tags(tmp_path: Path) -> None:
    freq_path = write_sensor(tmp_path / "cpu0" / "cpufreq" / "scaling_cur_freq", "1500000\n")
    reader = HostSensorReader(
        temp_settings=make_temp_settings([str(tmp_path / "unused_temp")]),
        freq_settings=make_freq_settings([freq_path]),
    )

    reading = reader.read_cpu_frequency()

    assert reading.name == "cpu_frequency"
    assert reading.value == 1500.0
    assert reading.unit == "mhz"
    assert reading.tags == {"cpu": "cpu0"}


def test_temperature_uses_configured_measurement_unit_divisor_and_tags(tmp_path: Path) -> None:
    temp_path = write_sensor(tmp_path / "thermal_zone0" / "temp", "42000\n")
    reader = HostSensorReader(
        temp_settings=SensorSettings(
            measurement="board_temperature",
            paths=[temp_path],
            unit="fahrenheit_source",
            divisor=100,
            tags={"sensor": "custom-zone", "board": "pi"},
        ),
        freq_settings=make_freq_settings([str(tmp_path / "unused_freq")]),
    )

    reading = reader.read_cpu_temperature()

    assert reading.name == "board_temperature"
    assert reading.value == 420.0
    assert reading.unit == "fahrenheit_source"
    assert reading.tags == {"sensor": "custom-zone", "board": "pi"}
