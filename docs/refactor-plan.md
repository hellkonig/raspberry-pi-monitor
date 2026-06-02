# Monitoring System Refactor Plan

Status: Active

## Goal
Grow the Raspberry Pi monitor into a reliable monitoring system with testable boundaries,
typed configuration, useful health reporting, reproducible builds, and clear operational
behavior.

## Scope
This project targets one Raspberry Pi running the collector, InfluxDB, and Grafana through
Docker Compose. It does not currently target fleet management, remote agents, distributed
storage, or horizontal scaling.

Operational expectations:
- Continue collecting after container restarts.
- Surface sensor and storage failures clearly.
- Recover cleanly after temporary InfluxDB unavailability.
- Retain data according to the configured retention period.
- Provide useful dashboards and alerts for unattended operation.
- Document backup, restore, upgrade, and rollback procedures.

## Principles
- Keep the layered architecture: domain, application, infrastructure, and composition.
- Make each boundary testable without Raspberry Pi hardware.
- Improve reliability before adding more metrics or services.
- Keep pull requests small and independently reviewable.
- Track implementation work with GitHub issues and link them from this document.

## Target Structure
```text
collector/
├── src/
│   ├── domain/
│   │   ├── entities.py
│   │   ├── ports.py
│   │   └── errors.py
│   ├── application/
│   │   ├── collector_service.py
│   │   └── health_service.py
│   ├── infrastructure/
│   │   ├── sensor_reader.py
│   │   ├── influxdb_writer.py
│   │   ├── http_server.py
│   │   └── prometheus_metrics.py
│   ├── config/
│   │   └── settings.py
│   └── main.py
└── tests/
    ├── unit/
    └── integration/
```

Split infrastructure modules into subpackages only when multiple implementations or
shared adapter logic justify the extra package depth.

## Milestone 1: Establish A Baseline
Create tests before changing runtime behavior.

- Add unit tests for sensor file reading and fallback paths.
- Add unit tests for config loading and environment overrides.
- Add unit tests for successful and failed collection cycles.
- Add tests for InfluxDB point construction.
- Add CI for syntax checks, linting, formatting, and tests.
- Align `README.md` and `SPEC.md` with files and behavior that actually exist.

Exit criteria:
- Core behavior is covered by tests.
- CI runs on pull requests.
- Documentation does not claim nonexistent files or endpoints.

## Milestone 2: Make Configuration A Typed Contract
Replace loosely typed sensor config with validated Pydantic models.

- Use `SensorSettings` for configured sensors instead of a raw `dict`.
- Validate positive intervals, timeouts, and divisors.
- Validate metrics port range and supported log levels.
- Require non-empty sensor paths and the InfluxDB token at startup.
- Use configured sensor unit, divisor, and tags instead of hardcoded values.
- Fail startup with clear configuration errors.

Exit criteria:
- Invalid config fails before background threads start.
- Sensor behavior is driven by validated config.

## Milestone 3: Strengthen Application Boundaries
Make collection generic and explicit.

- Rename `domain/interfaces.py` to `domain/ports.py`.
- Add domain errors for sensor reads, storage writes, and configuration failures.
- Replace sensor-specific application calls with `SensorSource.read_all()`.
- Write each collection cycle with `MetricsStorage.write_batch()`.
- Decide and document partial sensor failure behavior.
- Use timezone-aware UTC timestamps.

Recommended partial-failure policy:
- Collect available sensor readings.
- Record per-sensor failures in logs and metrics.
- Report degraded health when required sensors are unavailable.

Exit criteria:
- Adding a file-backed metric does not require application-layer changes.
- One collection cycle has explicit success, degraded, or failed semantics.

## Milestone 4: Separate HTTP And Telemetry
Keep `main.py` focused on dependency wiring and startup.

- Move HTTP serving into `infrastructure/http_server.py`.
- Move Prometheus metrics into `infrastructure/prometheus_metrics.py`.
- Remove the runtime monkey-patch of `storage.write`.
- Record collection successes, failures, durations, and written reading counts.
- Add per-sensor read error and storage write error metrics.
- Use structured log events without secrets.

Target metrics:
```text
collector_collections_total{status="success|degraded|failed"}
collector_collection_duration_seconds
collector_last_success_timestamp
collector_sensor_read_errors_total{sensor="..."}
collector_storage_write_errors_total
collector_readings_written_total
```

Exit criteria:
- Application telemetry is explicit and unit tested.
- `main.py` contains composition logic rather than implementation details.

## Milestone 5: Add Real Health Reporting
Replace the unconditional healthy response.

- Add `/live` for process liveness.
- Add `/ready` for operational readiness.
- Keep `/metrics` for Prometheus scraping.
- Include recent collection state, InfluxDB state, and sensor state in readiness.
- Return degraded or unhealthy state when collections become stale.
- Add HTTP endpoint tests.

Exit criteria:
- Operators can distinguish running, ready, degraded, and failed states.
- Health endpoints reflect actual collector behavior.

## Milestone 6: Harden Deployment And Builds
Make local and production behavior reproducible.

- Expose the collector health port if host access remains documented.
- Add a collector Docker healthcheck.
- Run the collector container as a non-root user.
- Add `.dockerignore`.
- Pin Grafana and Python base image versions.
- Add a Python dependency lockfile; prefer `uv` unless the project standard changes.
- Remove weak credential defaults from production guidance.
- Consider resource limits suitable for Raspberry Pi hosts.
- Document backup, restore, upgrade, rollback, and post-upgrade smoke-test steps.

Exit criteria:
- Docker Compose behavior matches the documentation.
- Builds are repeatable.
- Default deployment guidance avoids unsafe production settings.
- Operators can recover the single-host deployment after a failed upgrade.

## Milestone 7: Handle Temporary Storage Outages
Define behavior when InfluxDB is temporarily unavailable.

- Add bounded retries with backoff for storage writes.
- Keep write timeouts explicit and configurable.
- Decide and document whether failed readings are dropped or buffered locally.
- If buffering is added, bound disk usage and expose queue health through metrics.
- Add recovery tests for InfluxDB restart scenarios.

Exit criteria:
- Temporary storage outages have documented and tested behavior.
- Recovery does not require manually restarting the collector.

## Milestone 8: Add Integration Coverage
Test external boundaries after the core refactor is stable.

- Add InfluxDB write integration tests.
- Add HTTP health integration tests.
- Add an optional Docker Compose smoke test.
- Keep the default unit suite fast and hardware-independent.

Exit criteria:
- External adapter behavior is covered.
- The full stack has a documented smoke-test path.

## Milestone 9: Add Alerts And Dashboard Validation
Make the monitor useful when nobody is actively watching Grafana.

- Add alerts for high temperature and stale collection state.
- Add alerts for repeated sensor failures and storage write failures.
- Add disk usage monitoring for the Raspberry Pi host.
- Validate dashboard queries and alerts against the documented metric schema.
- Document how alert notifications are configured.

Exit criteria:
- Operators receive actionable notifications for common failure modes.
- Dashboard and alert queries are verified after deployment changes.

## Future Work
Consider these only after the milestones above are complete:

- Add memory, disk, network, voltage, throttling, and fan metrics.
- Add sensor adapters for procfs and Raspberry Pi-specific commands.
- Add release automation and dependency vulnerability scanning.

Do not add fleet management, Kubernetes, a message queue, microservices, or a plugin
framework unless the project scope changes.

## Issue Tracking
Create one GitHub issue per actionable group above and link the implementation PR.
Use milestones to track delivery order:

1. Baseline and CI
2. Typed configuration
3. Collector architecture
4. Telemetry and health
5. Deployment hardening
6. Storage outage handling
7. Integration coverage
8. Alerts and dashboard validation

## Document Lifecycle
Keep this file version controlled while the refactor is active. When the work is complete:

- Mark the status as `Completed`.
- Move durable design decisions into `docs/architecture.md` or decision records.
- Retain or remove this file based on whether it still provides useful historical context.
