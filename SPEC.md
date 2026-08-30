# Raspberry Pi Monitoring Dashboard - Technical Specification

## Project Overview

This repository contains a single-host monitoring stack for a Raspberry Pi. The stack
runs with Docker Compose and includes:

- a Python collector that reads CPU temperature and CPU frequency from the host `/sys`
  filesystem;
- InfluxDB 2.7 for time-series storage;
- Grafana for dashboard visualization.

The collector currently exposes a simple `/health` endpoint and Prometheus `/metrics`
endpoint on port `5000` inside the collector container. The checked-in Compose file does
not publish that port to the host.

## Runtime Architecture

```text
Raspberry Pi host
├── /sys/class/thermal                  mounted read-only into collector
├── /sys/devices/system/cpu             mounted read-only into collector
└── Docker Compose network
    ├── collector                       Python process, internal port 5000
    ├── influxdb                        InfluxDB 2.7, internal port 8086
    └── grafana                         Grafana, host port 3000
```

Data flow:

```text
/sys sensor files -> collector -> InfluxDB bucket -> Grafana dashboard
```

## Code Structure

```text
raspberry_pi_monitor/
├── collector/
│   ├── src/
│   │   ├── application/
│   │   │   └── collector_service.py
│   │   ├── config/
│   │   │   └── settings.py
│   │   ├── domain/
│   │   │   ├── errors.py
│   │   │   ├── entities.py
│   │   │   └── ports.py
│   │   ├── infrastructure/
│   │   │   ├── http_server.py
│   │   │   ├── influxdb_writer.py
│   │   │   └── sensor_reader.py
│   │   └── main.py
│   ├── tests/
│   │   └── unit/
│   ├── config.yaml
│   ├── Dockerfile
│   └── pyproject.toml
├── docs/
│   └── refactor-plan.md
├── grafana/provisioning/
├── docker-compose.yml
├── README.md
└── SPEC.md
```

## Collector Design

The collector follows a layered structure:

- `domain/` contains the `SensorReading` entity and typed ports.
- `application/` orchestrates collection cycles.
- `infrastructure/` contains adapters for host sensor files and InfluxDB writes.
- `config/` loads YAML and environment-backed settings.
- `main.py` wires settings, adapters, metrics, and the collector loop.

Application-facing ports:

```python
class SensorSource(Protocol):
    def read_all(self) -> SensorReadResult: ...


class MetricsStorage(Protocol):
    def write_batch(self, readings: list[SensorReading]) -> None: ...
```

These ports use Python's structural typing. Infrastructure adapters do not need to
inherit from the protocol explicitly; they satisfy a port by implementing methods with
compatible signatures. For example, `HostSensorReader.read_all()` makes
`HostSensorReader` a valid `SensorSource`, and `InfluxDBWriter.write_batch()` makes
`InfluxDBWriter` a valid `MetricsStorage`. The application depends on these port
contracts rather than the concrete adapter classes.

Current collection behavior:

1. Read every configured file-backed sensor through `SensorSource.read_all()`.
2. Retain contextual failures without discarding readings from healthy sensors.
3. Write all available readings to InfluxDB in one batch; do not write an empty batch.
4. Return `success` when every reading is stored, `degraded` when a partial batch is
   stored, or `failed` when no readings are available or the batch write fails.
5. Update the last successful collection timestamp after a successful full or partial
   batch write.

Each sensor failure records the sensor configuration key, exception type, and message.
Sensor read and storage adapters expose domain errors instead of leaking implementation
exceptions across the application boundary. The collector does not yet implement
readiness semantics or retry buffering; those are tracked in `docs/refactor-plan.md`.

## Configuration

Static collector defaults live in `collector/config.yaml`.

```yaml
collector:
  interval_seconds: 10
  log_level: INFO
  metrics_port: 5000

influxdb:
  url: "http://influxdb:8086"
  org: "raspberry-pi"
  bucket: "raspberry_pi"
  timeout_seconds: 10

sensors:
  cpu_temp:
    measurement: "cpu_temperature"
    paths:
      - "/sys/class/thermal/thermal_zone0/temp"
      - "/sys/class/thermal/thermal_zone1/temp"
    unit: "celsius"
    divisor: 1000
    tags:
      sensor: "thermal_zone0"
    description: "CPU temperature in Celsius"
  cpu_frequency:
    measurement: "cpu_frequency"
    paths:
      - "/sys/devices/system/cpu/cpu0/cpufreq/scaling_cur_freq"
      - "/sys/devices/system/cpu/cpu1/cpufreq/scaling_cur_freq"
    unit: "mhz"
    divisor: 1000
    tags:
      cpu: "cpu0"
    description: "CPU frequency in MHz"

retention:
  days: 30
```

Runtime secrets and deployment values are supplied through `.env`, which is consumed by
Docker Compose. Important variables include:

- `INFLUXDB_TOKEN`
- `INFLUXDB_USER`
- `INFLUXDB_PASSWORD`
- `INFLUXDB_ORG`
- `INFLUXDB_BUCKET`
- `INFLUXDB_RETENTION`
- `GRAFANA_USER`
- `GRAFANA_PASSWORD`

The collector supports environment overrides for collector and InfluxDB settings such as
`COLLECTOR_INTERVAL`, `COLLECTOR_LOG_LEVEL`, `COLLECTOR_METRICS_PORT`, `INFLUXDB_URL`,
`INFLUXDB_ORG`, `INFLUXDB_BUCKET`, `INFLUXDB_TOKEN`, and `INFLUXDB_TIMEOUT`.

### Configuration Resolution

The collector builds one validated `Settings` object at startup. That object is the
runtime source of truth. Configuration values are resolved in this order:

1. Code defaults in `collector/src/config/settings.py`.
2. Project defaults in `collector/config.yaml`.
3. Operator overrides from environment variables and `.env`.

YAML and environment variables have different roles:

- `collector/config.yaml` stores non-secret project defaults, such as collection
  intervals, sensor paths, and default InfluxDB connection names.
- Environment variables store deployment-specific values and secrets, especially
  `INFLUXDB_TOKEN`, which should not be committed to the repository.

Current collector setting sources:

| Setting | Code default | YAML key | Environment override |
|---------|--------------|----------|----------------------|
| Collector interval | `10` | `collector.interval_seconds` | `COLLECTOR_INTERVAL` |
| Collector log level | `INFO` | `collector.log_level` | `COLLECTOR_LOG_LEVEL` |
| Collector metrics port | `5000` | `collector.metrics_port` | `COLLECTOR_METRICS_PORT` |
| InfluxDB URL | `http://influxdb:8086` | `influxdb.url` | `INFLUXDB_URL` |
| InfluxDB org | `raspberry-pi` | `influxdb.org` | `INFLUXDB_ORG` |
| InfluxDB bucket | `raspberry_pi` | `influxdb.bucket` | `INFLUXDB_BUCKET` |
| InfluxDB token | Required at startup | `influxdb.token` | `INFLUXDB_TOKEN` |
| InfluxDB timeout | `10` | `influxdb.timeout_seconds` | `INFLUXDB_TIMEOUT` |
| Retention days | `30` | `retention.days` | None in the collector settings |
| Sensor config | CPU defaults | `sensors.<name>` | None in the collector settings |

Environment overrides apply to collector and InfluxDB settings only. Sensor paths and
retention days are currently configured through YAML.

Startup validation rejects non-positive intervals, timeouts, retention days, and sensor
divisors; metrics ports outside `1..65535`; unsupported log levels; empty sensor paths or
measurement names; and a missing or empty InfluxDB token. The host sensor reader uses
each sensor's configured `measurement`, `unit`, `divisor`, and `tags` when producing
readings.

The sensor mapping key identifies the configuration entry, while `measurement` controls
the persisted InfluxDB measurement name. These identifiers already differ for CPU
temperature: the configuration key is `cpu_temp`, while existing data and Grafana
queries use `cpu_temperature`. Keeping the identifiers separate allows configuration
keys to remain independent from the persisted measurement schema. The defaults preserve
`cpu_temp -> cpu_temperature` and `cpu_frequency -> cpu_frequency`. For compatibility,
a custom sensor mapping that omits `measurement` uses its mapping key as the measurement
name.

## Stored Measurements

The collector writes one InfluxDB point per reading and submits the available points in
one batch per collection cycle:

- measurement: `cpu_temperature`
  - field: `value`
  - tags: `unit=celsius`, `sensor=thermal_zone0`
- measurement: `cpu_frequency`
  - field: `value`
  - tags: `unit=mhz`, `cpu=cpu0`

Timestamps are generated as timezone-aware UTC values at read time. The generic
collection behavior does not change existing measurement names, fields, units, or tags.

## HTTP And Metrics

Current collector endpoints:

- `GET /health` returns a static healthy response.
- `GET /metrics` returns Prometheus metrics from the process registry.

`infrastructure/http_server.py` owns the request handler and background server lifecycle.
`main.py` supplies the existing Prometheus registry renderer, starts the server, and
stops it during process cleanup. Metric definitions and write tracking remain in
`main.py` until the collection telemetry follow-up described in `docs/refactor-plan.md`.

The existing `cpu_temperature_celsius` and `cpu_frequency_mhz` gauges are updated after
a successful batch write. Prometheus extraction remains follow-up refactor work.

Because `docker-compose.yml` does not publish collector port `5000`, these endpoints are
available inside the collector container and Docker network by default.

## Build And Deployment

Primary repository commands:

```bash
docker compose config
docker compose up --build -d
docker compose ps
docker compose logs -f collector
docker compose down
```

The collector image is built from `collector/Dockerfile`, installs the project from
`collector/pyproject.toml`, copies `src/` and `config.yaml`, sets `PYTHONPATH=/app`, and
runs `python -m src.main`.

## Testing And CI

The default test suite is under `collector/tests/unit/` and does not require Raspberry Pi
hardware, Docker, InfluxDB, or Grafana.

Local checks:

```bash
python3 -m compileall collector/src

cd collector
python3 -m pytest
ruff check .
ruff format --check .
```

CI runs these checks for pull requests and pushes to `main` using
`.github/workflows/ci.yml`.
