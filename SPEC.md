# Raspberry Pi Monitoring Dashboard - Technical Specification

## Project Overview

A containerized monitoring dashboard for Raspberry Pi that tracks CPU temperature and CPU frequency, with future extensibility for additional metrics.

---

## 1. Architecture Overview

### High-Level Architecture

```
┌─────────────────────────────────────────────────────────────────────┐
│                        Raspberry Pi Host                            │
│                                                                      │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │                    Docker Network (bridge)                    │ │
│  │                                                                  │ │
│  │    ┌─────────────────┐        ┌─────────────────────────────┐  │ │
│  │    │   collector     │        │         influxdb            │  │ │
│  │    │   Python 3.11   │───────▶│    Time-series Database     │  │ │
│  │    │   Port: 5000    │        │    Port: 8086               │  │ │
│  │    └─────────────────┘        └─────────────┬───────────────┘  │ │
│  │                                            │                   │ │
│  │         ┌─────────────────────────────────┴───────────────┐   │ │
│  │         │                    grafana                       │   │ │
│  │         │              Visualization Platform              │   │ │
│  │         │                   Port: 3000                     │   │ │
│  │         └───────────────────────────────────────────────────┘   │ │
│  └────────────────────────────────────────────────────────────────┘ │
│                                                                      │
│  ┌────────────────────────────────────────────────────────────────┐ │
│  │                    Host Volume Mounts (read-only)             │ │
│  │    - /sys/class/thermal → /host/thermal                        │ │
│  │    - /sys/devices/system/cpu → /host/cpu                      │ │
│  └────────────────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────────────────┘
```

### Data Flow

```
┌──────────────┐      ┌──────────────┐      ┌──────────────┐
│   Sensor    │      │   Collector │      │  InfluxDB   │
│   Reading   │─────▶│   Process   │─────▶│   Storage    │
└──────────────┘      └──────────────┘      └──────────────┘
                                                │
                                                ▼
                                         ┌──────────────┐
                                         │   Grafana    │
                                         │   Display    │
                                         └──────────────┘
```

---

## 2. Codebase Structure

Following Clean Architecture principles with clear separation of concerns:

```
raspberry-pi-monitor/
├── .gitignore
├── .env.example                    # Environment template (secrets)
├── README.md                       # User-facing documentation
├── SPEC.md                         # This file - technical specification
├── docker-compose.yml              # Container orchestration
│
├── collector/                      # Python collector service
│   ├── src/
│   │   ├── __init__.py
│   │   ├── main.py                 # Entry point, application bootstrap
│   │   ├── config/
│   │   │   ├── __init__.py
│   │   │   └── settings.py         # Configuration loader (Pydantic)
│   │   ├── domain/
│   │   │   ├── __init__.py
│   │   │   ├── entities.py         # Domain models (SensorReading)
│   │   │   └── interfaces.py       # Abstract interfaces (ports)
│   │   ├── infrastructure/
│   │   │   ├── __init__.py
│   │   │   ├── sensor_reader.py   # Reads from /sys filesystem
│   │   │   └── influxdb_writer.py # Writes to InfluxDB
│   │   └── application/
│   │       ├── __init__.py
│   │       └── collector_service.py # Orchestrates reading + writing
│   │
│   ├── tests/                      # Unit and integration tests
│   │   ├── __init__.py
│   │   ├── test_sensor_reader.py
│   │   ├── test_influxdb_writer.py
│   │   └── test_collector_service.py
│   │
│   ├── Dockerfile                  # Python application image
│   ├── requirements.txt            # Python dependencies
│   └── config.yaml                # Default configuration
│
├── grafana/
│   └── provisioning/
│       ├── dashboards/
│       │   └── default-dashboard.json  # Pre-configured dashboard
│       └── datasources/
│           └── influxdb.yaml      # Auto-provisioned data source
│
└── scripts/
    └── wait-for-influxdb.sh       # Health check script
```

---

## 3. Technology Stack

| Component | Technology | Version | Justification |
|-----------|------------|---------|---------------|
| Language | Python | 3.11-slim | User familiarity, broad ecosystem |
| Database | InfluxDB | 2.7 | Purpose-built for time-series, built-in retention |
| Visualization | Grafana | 11 | Industry standard, extensive features |
| Container | Docker | Latest | User's existing knowledge |
| Orchestration | Docker Compose | 2.x | Single-command deployment |

### Python Dependencies

| Package | Purpose | Version Constraint |
|---------|---------|-------------------|
| pydantic | Configuration validation | >=2.0 |
| pydantic-settings | Settings management | >=2.0 |
| influxdb-client | InfluxDB v2 API | >=1.40 |
| structlog | Structured logging | >=24.0 |
| prometheus-client | Metrics exposure | >=0.19 |
| pyyaml | YAML config parsing | >=6.0 |

---

## 4. Configuration Design

### Design Principles

1. **Configuration over hardcoding** - All tunable values in config file
2. **Environment variable overrides** - Production secrets via env vars
3. **Type safety** - Pydantic models with validation
4. **12-factor compliance** - No hardcoded secrets

### Configuration Hierarchy

```
config.yaml (defaults)
    └── Environment variables (overrides)
```

### Config Schema (YAML)

```yaml
# collector/config.yaml

collector:
  interval_seconds: 10
  log_level: INFO
  metrics_port: 5000

influxdb:
  url: "http://influxdb:8086"
  org: "raspberry-pi"
  bucket: "raspberry_pi"
  token: "${INFLUXDB_TOKEN}"  # Overridden by env var
  timeout_seconds: 10

sensors:
  cpu_temp:
    path: "/host/thermal/thermal_zone0/temp"
    unit: "celsius"
    divisor: 1000
  cpu_frequency:
    path: "/host/cpu/cpu0/cpufreq/scaling_cur_freq"
    unit: "mhz"
    divisor: 1000

retention:
  days: 30
```

### Environment Variables (.env)

```bash
# .env.example
INFLUXDB_TOKEN=your-influxdb-token-here
GRAFANA_PASSWORD=your-secure-password
```

---

## 5. Domain Design

### Entities (Domain Models)

```python
# collector/src/domain/entities.py

from dataclasses import dataclass
from datetime import datetime
from typing import Optional

@dataclass(frozen=True)
class SensorReading:
    """Immutable domain entity representing a sensor reading."""
    name: str
    value: float
    unit: str
    timestamp: datetime
    tags: Optional[dict[str, str]] = None

@dataclass
class SystemMetrics:
    """Aggregate of all system metrics at a point in time."""
    cpu_temperature: SensorReading
    cpu_frequency: SensorReading
    collected_at: datetime
```

### Interfaces (Ports)

```python
# collector/src/domain/interfaces.py

from abc import ABC, abstractmethod
from typing import Protocol

class SensorReader(Protocol):
    """Port for reading system sensors."""
    def read_cpu_temperature(self) -> SensorReading: ...
    def read_cpu_frequency(self) -> SensorReading: ...

class MetricsStorage(Protocol):
    """Port for storing metrics."""
    def write(self, reading: SensorReading) -> None: ...
    def write_batch(self, readings: list[SensorReading]) -> None: ...
```

---

## 6. Infrastructure Implementation

### Sensor Reader

```python
# collector/src/infrastructure/sensor_reader.py

import os
from pathlib import Path
from datetime import datetime

class HostSensorReader:
    """Reads CPU metrics from /sys filesystem (host mounted)."""
    
    def __init__(self, base_path: Path = Path("/host")):
        self._base_path = base_path
    
    def read_cpu_temperature(self) -> SensorReading:
        temp_file = self._base_path / "thermal" / "thermal_zone0" / "temp"
        raw_value = int(temp_file.read_text().strip())
        return SensorReading(
            name="cpu_temperature",
            value=raw_value / 1000,  # Convert m°C to °C
            unit="celsius",
            timestamp=datetime.utcnow(),
            tags={"sensor": "thermal_zone0"}
        )
```

### InfluxDB Writer

```python
# collector/src/infrastructure/influxdb_writer.py

from influxdb_client import InfluxDBClient, Point
from influxdb_client.client.write_api import SYNCHRONOUS

class InfluxDBWriter:
    """Writes sensor readings to InfluxDB."""
    
    def __init__(self, url: str, token: str, org: str, bucket: str):
        self._client = InfluxDBClient(url=url, token=token, org=org)
        self._write_api = self._client.write_api(write_options=SYNCHRONOUS)
        self._bucket = bucket
    
    def write(self, reading: SensorReading) -> None:
        point = (
            Point(reading.name)
            .field("value", reading.value)
            .tag("unit", reading.unit)
        )
        if reading.tags:
            for key, value in reading.tags.items():
                point = point.tag(key, value)
        self._write_api.write(bucket=self._bucket, record=point)
```

---

## 7. Application Service

### Collector Service

```python
# collector/src/application/collector_service.py

import logging
import time
from typing import Protocol

logger = logging.getLogger(__name__)

class CollectorService:
    """Orchestrates sensor reading and storage."""
    
    def __init__(
        self,
        sensor_reader: SensorReader,
        storage: MetricsStorage,
        interval_seconds: int = 10
    ):
        self._sensor_reader = sensor_reader
        self._storage = storage
        self._interval = interval_seconds
        self._running = False
    
    def start(self) -> None:
        """Main collection loop."""
        logger.info(f"Starting collector with {self._interval}s interval")
        self._running = True
        
        while self._running:
            try:
                self._collect_once()
            except Exception as e:
                logger.error(f"Collection failed: {e}", exc_info=True)
            
            time.sleep(self._interval)
    
    def _collect_once(self) -> None:
        """Single collection iteration."""
        cpu_temp = self._sensor_reader.read_cpu_temperature()
        cpu_freq = self._sensor_reader.read_cpu_frequency()
        
        self._storage.write(cpu_temp)
        self._storage.write(cpu_freq)
        
        logger.debug(f"Collected: temp={cpu_temp.value:.1f}°C, freq={cpu_freq.value:.0f}MHz")
```

---

## 8. Logging Design

### Structured Logging

- **Format**: JSON for machine parsing
- **Library**: structlog
- **Log levels**:
  - DEBUG: Detailed sensor values
  - INFO: Collection cycle start/complete
  - WARNING: Sensor read failures
  - ERROR: InfluxDB write failures

### Sample Output

```json
{
  "event": "collection_complete",
  "timestamp": "2026-05-07T12:00:00Z",
  "metrics": {
    "cpu_temperature": 45.2,
    "cpu_frequency": 1500.0
  },
  "duration_ms": 12
}
```

---

## 9. Observability

### Prometheus Metrics

Expose metrics at `http://collector:5000/metrics`:

```python
from prometheus_client import Counter, Gauge

collection_errors = Counter(
    'collector_errors_total',
    'Total collection errors',
    ['error_type']
)

cpu_temperature = Gauge(
    'cpu_temperature_celsius',
    'Current CPU temperature in Celsius'
)
```

### Health Check Endpoint

```
GET http://collector:5000/health
```

Response:
```json
{
  "status": "healthy",
  "version": "1.0.0",
  "last_collection": "2026-05-07T12:00:00Z"
}
```

---

## 10. Error Handling Strategy

| Scenario | Handling | Recovery |
|----------|----------|----------|
| Sensor file not found | Log error, skip reading | Continue to next sensor |
| Invalid sensor value | Log warning, use last known | Report as unavailable |
| InfluxDB connection fail | Retry 3x with backoff | Log error, continue collection |
| Container restart | Systemd auto-restart | Preserve last state |

---

## 11. Security Considerations

| Area | Implementation |
|------|----------------|
| Secrets | Environment variables only, never in config |
| File access | Read-only mounts for /sys |
| Network | Docker internal network only |
| Grafana | Basic auth enabled |
| InfluxDB | Token-based auth |

---

## 12. Future Extensibility

### Adding New Metrics (Phase 2+)

1. Add sensor path to `config.yaml`
2. Implement new reader in `infrastructure/sensor_reader.py`
3. Add to collection in `collector_service.py`
4. Create new dashboard panel in Grafana

### Example: Memory Usage

```yaml
sensors:
  # Existing sensors...
  memory_usage:
    path: "/host/meminfo"
    parser: "meminfo"  # Custom parser for /proc/meminfo
    unit: "percent"
```

### Phase 2: Next.js Migration

When replacing Grafana with Next.js:
1. Next.js queries InfluxDB via HTTP API (same data source)
2. Keep InfluxDB - no data migration needed
3. Optionally keep Grafana as admin/debug tool
4. Next.js reads from `http://influxdb:8086/api/v2/query`

---

## 13. Testing Strategy

### Unit Tests

| Component | Test Coverage |
|-----------|---------------|
| Sensor reader | Mock /sys files, verify parsing |
| InfluxDB writer | Mock client, verify line protocol |
| Config loading | Validate schema, env override |

### Integration Tests

- Test against real InfluxDB (docker-compose service)
- Test full collection cycle
- Verify data appears in Grafana

### Test Directory Structure

```
collector/tests/
├── fixtures/
│   ├── mock_cpu_temp
│   └── mock_cpu_freq
├── unit/
│   ├── test_sensor_reader.py
│   └── test_config.py
└── integration/
    └── test_full_collection.py
```

---

## 14. Deployment

### One-Command Deploy

```bash
# Clone and start
git clone https://github.com/yourusername/raspberry-pi-monitor.git
cd raspberry-pi-monitor
cp .env.example .env
# Edit .env with your secrets
docker-compose up -d
```

### Health Check

```bash
# Verify all containers
docker-compose ps

# Check logs
docker-compose logs -f collector

# Verify Grafana
curl -s http://localhost:3000/api/health
```

---

## 15. Data Retention

| Setting | Value | Configurable |
|---------|-------|--------------|
| Default retention | 30 days | Yes (config.yaml) |
| InfluxDB bucket | raspberry_pi | Yes (config.yaml) |
| Collection interval | 10 seconds | Yes (config.yaml) |

---

## 16. Acceptance Criteria

### Functional Requirements

- [ ] CPU temperature displayed in Grafana (°C)
- [ ] CPU frequency displayed in Grafana (MHz)
- [ ] Data retained for 30 days
- [ ] Dashboard accessible via `http://<pi-ip>:3000`
- [ ] Basic auth required to access Grafana

### Non-Functional Requirements

- [ ] All services in Docker containers
- [ ] Configuration via YAML file
- [ ] Secrets via environment variables
- [ ] Structured logging (JSON)
- [ ] Health check endpoints
- [ ] README with setup instructions

### Portability

- [ ] Works on Raspberry Pi (ARM64)
- [ ] Works on x86 devices
- [ ] Codebase follows Clean Architecture

---

## 17. Version History

| Version | Date | Changes |
|---------|------|---------|
| 1.0.0 | 2026-05-07 | Initial specification |

---

## 18. References

- [InfluxDB v2 Documentation](https://docs.influxdata.com/influxdb/v2/)
- [Grafana Documentation](https://grafana.com/docs/)
- [12-Factor App](https://12factor.net/)
- [Clean Architecture](https://blog.cleancoder.com/uncle-bob/2012/08/13/the-clean-architecture.html)