# Raspberry Pi Monitoring Dashboard

[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

A containerized monitoring dashboard for Raspberry Pi that tracks CPU temperature and CPU frequency, with future extensibility for additional metrics.

## Features

- **CPU Temperature Monitoring** - Real-time temperature display with gauge and history chart
- **CPU Frequency Monitoring** - Current frequency and historical trends
- **Data Retention** - 30 days of historical data (configurable)
- **Containerized** - All components run in Docker containers
- **Auto-provisioned** - Grafana dashboard configures automatically

## Architecture

```
┌─────────────────────────────────────────────────────┐
│              Docker Network                          │
├─────────────────────────────────────────────────────┤
│  ┌─────────────────┐    ┌─────────────────────┐   │
│  │   collector     │    │   influxdb          │   │
│  │   Python        │───▶│   :8086             │   │
│  │   :5000         │    └─────────────────────┘   │
│  └─────────────────┘           │                  │
│                               │                    │
│         ┌─────────────────────┴───────────────┐  │
│         │          grafana (:3000)            │  │
│         └──────────────────────────────────────┘  │
└─────────────────────────────────────────────────────┘
```

## Prerequisites

- Docker with Docker Compose
- A Linux host with readable CPU temperature and frequency files under `/sys`

## Quick Start

### 1. Clone the Repository

```bash
git clone https://github.com/YOUR_USERNAME/raspberry-pi-monitor.git
cd raspberry-pi-monitor
```

### 2. Configure Environment

```bash
# Copy the example environment file
cp .env.example .env

# Edit .env with your settings
nano .env
```

Required settings in `.env`:
- `INFLUXDB_TOKEN` - Generate a secure token
- `GRAFANA_PASSWORD` - Your Grafana admin password

### 3. Start Services

```bash
# Start all containers
docker compose up --build -d

# Check status
docker compose ps
```

### 4. Access Dashboard

Open your browser:
- **URL**: `http://localhost:3000` (or `http://raspberrypi.local:3000` on Pi)
- **Username**: `admin` (or whatever you set)
- **Password**: Whatever you set in `.env`

## Configuration

Use `collector/config.yaml` for non-secret collector defaults such as intervals and
sensor paths, units, divisors, and tags. Use `.env` for deployment-specific values and
secrets such as `INFLUXDB_TOKEN`. When both are set, environment variables override YAML
values.
The collector validates configuration before starting collection; invalid intervals,
ports, log levels, timeouts, divisors, empty sensor paths, or a missing InfluxDB token
fail startup.

### Change Collection Interval

Edit `collector/config.yaml`:

```yaml
collector:
  interval_seconds: 10  # Change this value
```

Or override it for a deployment with an environment variable:

```bash
COLLECTOR_INTERVAL=30
```

### Change Data Retention

Edit `.env`:
```
INFLUXDB_RETENTION=30d
```

### Sensor Settings

Sensor fallback paths and value conversion are configured in `collector/config.yaml`:

```yaml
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
```

`measurement` controls the InfluxDB series name. Keep the default unless you also update
the corresponding Grafana queries.

The collector reads every file-backed sensor defined under `sensors`. Adding another
sensor with the same file-and-divisor model requires configuration only; it does not
require application-layer changes.

Each collection interval reads all configured sensors and writes the available readings
to InfluxDB in one batch. A cycle is `success` when every sensor is stored, `degraded`
when valid readings are stored despite one or more sensor failures, and `failed` when no
sensor can be read or the storage write fails. Sensor failures are logged with the
configuration key, error type, and message.

## Monitoring Services

### Check Container Logs

```bash
# All containers
docker compose logs -f

# Specific container
docker compose logs -f collector
docker compose logs -f influxdb
docker compose logs -f grafana
```

### Health Checks

The collector serves `/health` and `/metrics` on port `5000` inside the collector
container. The current Compose file does not publish this port to the host.

```bash
# Collector health
docker compose exec collector python -c "from urllib.request import urlopen; print(urlopen('http://localhost:5000/health').read().decode())"

# Grafana health
curl http://localhost:3000/api/health

# Prometheus metrics
docker compose exec collector python -c "from urllib.request import urlopen; print(urlopen('http://localhost:5000/metrics').read().decode())"
```

## Maintenance

### Stop Services

```bash
docker compose down
```

### Update

```bash
git pull
docker compose build
docker compose up -d
```

### Clear All Data

```bash
docker compose down -v
```

## Project Structure

```
raspberry-pi-monitor/
├── docker-compose.yml       # Container orchestration
├── LICENSE                  # Apache 2.0 License
├── .env                    # Environment variables (secrets)
├── .env.example            # Environment template
├── .gitignore              # Git ignore rules
├── SPEC.md                 # Technical specification
│
├── collector/              # Python metrics collector
│   ├── src/
│   │   ├── main.py         # Entry point
│   │   ├── config/         # Configuration
│   │   ├── domain/         # Domain models and ports
│   │   ├── infrastructure/ # External integrations
│   │   └── application/   # Business logic
│   ├── config.yaml         # Default config
│   ├── tests/              # Unit tests
│   ├── pyproject.toml      # Python package metadata and dependencies
│   └── Dockerfile          # Container image
│
├── grafana/                # Grafana provisioning
│   └── provisioning/
│       ├── datasources/    # Auto-provisioned data sources
│       └── dashboards/     # Pre-configured dashboards
│
└── docs/                  # Refactor plans and durable project notes
```

## Development Checks

Run these from the repository root unless noted:

```bash
docker compose config
python3 -m compileall collector/src

cd collector
python3 -m pytest
ruff check .
ruff format --check .
```

## Troubleshooting

### No Data in Grafana

1. Check collector logs: `docker compose logs collector`
2. Verify InfluxDB is receiving data:
   ```bash
   docker compose exec influxdb influx query 'from(bucket:"raspberry_pi") |> limit(n:5)'
   ```
3. Check `/sys` mounts are accessible from container

### Container Won't Start

1. Check Docker is running: `docker ps`
2. Check port 3000 is not in use: `lsof -i :3000`
3. Verify `.env` file exists with valid values

### Permission Denied

Ensure your user is in the docker group:
```bash
sudo usermod -aG docker $USER
# Log out and back in
```

## License

Licensed under the Apache License, Version 2.0. See [LICENSE](LICENSE) for details.
