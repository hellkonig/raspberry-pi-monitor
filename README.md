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
- Access to `/sys` filesystem (on Raspberry Pi or x86 with simulated data)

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
docker-compose up -d

# Check status
docker-compose ps
```

### 4. Access Dashboard

Open your browser:
- **URL**: `http://localhost:3000` (or `http://raspberrypi.local:3000` on Pi)
- **Username**: `admin` (or whatever you set)
- **Password**: Whatever you set in `.env`

## Configuration

### Change Collection Interval

Edit `collector/config.yaml`:

```yaml
collector:
  interval_seconds: 10  # Change this value
```

### Change Data Retention

Edit `.env`:
```
INFLUXDB_RETENTION=30d
```

### Add More Metrics

1. Add sensor path to `collector/config.yaml`
2. Implement reader in `collector/src/infrastructure/sensor_reader.py`
3. Add to collection in `collector/src/application/collector_service.py`

## Monitoring Services

### Check Container Logs

```bash
# All containers
docker-compose logs -f

# Specific container
docker-compose logs -f collector
docker-compose logs -f influxdb
docker-compose logs -f grafana
```

### Health Checks

```bash
# Collector health
curl http://localhost:5000/health

# Grafana health
curl http://localhost:3000/api/health

# Prometheus metrics
curl http://localhost:5000/metrics
```

## Maintenance

### Stop Services

```bash
docker-compose down
```

### Update

```bash
git pull
docker-compose build
docker-compose up -d
```

### Clear All Data

```bash
docker-compose down -v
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
│   │   ├── domain/         # Domain models & interfaces
│   │   ├── infrastructure/ # External integrations
│   │   └── application/   # Business logic
│   ├── config.yaml         # Default config
│   ├── pyproject.toml      # Python dependencies
│   └── Dockerfile          # Container image
│
├── grafana/                # Grafana provisioning
│   └── provisioning/
│       ├── datasources/    # Auto-provisioned data sources
│       └── dashboards/     # Pre-configured dashboards
│
└── scripts/               # Utility scripts
```

## Troubleshooting

### No Data in Grafana

1. Check collector logs: `docker-compose logs collector`
2. Verify InfluxDB is receiving data:
   ```bash
   docker-compose exec influxdb influx query 'from(bucket:"raspberry_pi") |> limit(n:5)'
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