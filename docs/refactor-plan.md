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

### Issue #2 Detailed Plan: Baseline Coverage And CI
GitHub issue `#2` tracks this milestone. Treat this work as a safety baseline before
changing runtime behavior in later milestones.

Starting point before issue `#2` work:
- `collector/pyproject.toml` defines `pytest`, `pytest-cov`, and `ruff` as optional dev
  dependencies, but there is no `collector/tests/` suite yet.
- Runtime code has testable units for settings loading, sensor fallback reads, collection
  orchestration, and InfluxDB point construction.
- `README.md` and `SPEC.md` mention files or behavior that do not fully match the
  repository, including nonexistent test files, `requirements.txt`, scripts, and some
  host mount/config path details.

Implementation steps:
1. Create a focused test layout under `collector/tests/unit/` with shared fixtures only
   when duplication becomes meaningful.
2. Add sensor reader tests for:
   - reading the first available configured path;
   - falling back when earlier paths are missing;
   - raising a clear error when no configured path exists;
   - raising on invalid numeric sensor content;
   - preserving current CPU temperature and frequency names, units, divisors, and tags.
3. Add settings tests for:
   - loading defaults when `collector/config.yaml` is absent;
   - loading collector, InfluxDB, retention, and sensor values from YAML;
   - converting a single sensor path string into a one-item list;
   - applying environment overrides for required runtime values such as
     `INFLUXDB_TOKEN`;
   - preserving the current `get_sensor_paths()` behavior for missing sensors.
4. Add collector service tests with fake sensor and storage ports for:
   - one successful collection cycle writing temperature and frequency readings;
   - `last_collection_time` being updated after successful writes;
   - sensor failures propagating from the cycle so the outer loop can log them;
   - storage failures propagating and not being silently swallowed.
5. Add InfluxDB writer tests without requiring a real InfluxDB service by monkeypatching
   the client and write API. Cover:
   - measurement name, `value` field, `unit` tag, timestamp, and custom tags for one
     reading;
   - batch writes preserving all readings;
   - failures being logged and re-raised.
6. Add pull-request CI under `.github/workflows/` that runs from the repository root and
   verifies:
   - `python3 -m compileall collector/src`;
   - install of `collector` with dev dependencies;
   - `ruff check .` and `ruff format --check .` from `collector/`;
   - `python3 -m pytest` from `collector/`.
7. Update `README.md` and `SPEC.md` so they describe the files, commands, endpoints, and
   configuration that actually exist after the baseline work.

Documentation cleanup checklist:
- Replace nonexistent `requirements.txt` references with `collector/pyproject.toml`.
- Remove or add any referenced `scripts/` paths instead of leaving stale entries.
- Align documented sensor config with the current `paths` list format.
- Align host mount paths, collector health/metrics endpoints, and Docker Compose command
  spelling with the checked-in `docker-compose.yml`.
- Avoid documenting future milestone behavior as if it already exists.

Acceptance details:
- The default unit suite must not require Raspberry Pi hardware, Docker, InfluxDB, or
  Grafana.
- Tests should use temporary files and fake ports rather than `/sys` or network services.
- Baseline tests should avoid changing measurement names, tags, endpoint paths, or
  collection behavior.
- Any small extraction made only to enable tests must be behavior-preserving and covered
  in the same change.
- CI should fail on syntax errors, lint issues, formatting drift, and unit test failures.

Out of scope for issue `#2`:
- Replacing raw sensor config with typed Pydantic models.
- Renaming `domain/interfaces.py` to `domain/ports.py`.
- Generic multi-sensor collection.
- New health endpoint semantics beyond documenting the current `/health` and `/metrics`.
- InfluxDB integration tests or Docker Compose smoke tests.

Implementation status:
- Unit tests now cover sensor fallback reads, settings loading and environment overrides,
  collection-cycle success and failure behavior, and InfluxDB point construction.
- CI is defined in `.github/workflows/ci.yml`.
- `README.md` and `SPEC.md` describe the current repository structure, Compose behavior,
  collector endpoints, configuration, and local verification commands.
- PR review clarifications were folded back into the docs: `README.md` now states the
  operator-facing configuration guidance, and `SPEC.md` documents the general
  configuration resolution model without turning PR implementation details into durable
  architecture documentation.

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

Implementation status:
- `Settings.sensors` now uses typed `SensorSettings` values instead of raw nested
  dictionaries.
- Collector, InfluxDB, retention, and sensor settings are validated at startup,
  including intervals, timeouts, divisors, metrics port range, supported log levels,
  sensor paths, and the required InfluxDB token.
- The host sensor reader now receives validated sensor settings and uses configured
  units, divisors, and tags when producing readings.
- Unit tests cover successful settings loading, environment overrides, rejected invalid
  values, required token behavior, and config-driven sensor conversion.
- `README.md` and `SPEC.md` document the typed configuration contract and startup
  validation behavior.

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

### Milestone 3 Delivery Plan
Deliver this milestone through two sequential pull requests. Keep tests and documentation
in the same pull request as the behavior they cover. The second pull request should be
based on the first and merged only after the sensor contract is established.

#### Pull Request 1: Prepare The Generic Sensor Contract
Suggested branch: `refactor/prepare-generic-sensor-contract`

Scope:
- Rename `domain/interfaces.py` to `domain/ports.py` and update imports without changing
  runtime behavior.
- Add an explicit measurement name to `SensorSettings` so configuration keys do not
  implicitly define persisted InfluxDB measurement names.
- Configure `cpu_temp` to continue producing `cpu_temperature`, and keep
  `cpu_frequency` unchanged.
- Make the existing host sensor reader use the configured measurement name while it
  continues to expose the current CPU-specific methods.
- Update configuration and sensor reader tests for the new field.
- Update `README.md` and `SPEC.md` if the documented configuration contract changes.

Compatibility requirements:
- Do not change existing measurement names, fields, units, or tags.
- Do not change collection order, write behavior, failure behavior, or health semantics.
- Existing YAML sensor keys must remain valid.

Suggested commits:
```text
refactor(domain): rename interfaces module to ports
refactor(config): make sensor measurement identity explicit
```

Review focus:
- Confirm the port rename preserves the layered boundaries.
- Confirm sensor identity is explicit without changing the existing InfluxDB schema or
  Grafana queries.

Implementation status:
- `domain/interfaces.py` has been renamed to `domain/ports.py` with runtime imports
  updated.
- `SensorSettings.measurement` now separates the configuration key from the persisted
  InfluxDB measurement name.
- Existing CPU measurements, collection behavior, and YAML keys remain unchanged.
- Settings, sensor reader, and documentation coverage describe the compatibility
  behavior for omitted custom measurement names.

#### Pull Request 2: Implement Generic Collection Cycles
Suggested branch: `refactor/generic-collection-cycles`

Scope:
- Add domain errors and result types for sensor reads, storage writes, and collection
  outcomes.
- Replace CPU-specific application calls with `SensorSource.read_all()`.
- Make the host sensor source iterate over the validated sensor configuration rather
  than requiring one method per configured file-backed sensor.
- Submit available readings through one `MetricsStorage.write_batch()` call per cycle.
- Represent each cycle as `success`, `degraded`, or `failed`.
- Preserve the existing Prometheus gauge behavior while adapting metric tracking to
  batch writes. Moving HTTP and Prometheus code out of `main.py` remains Milestone 4.
- Add unit tests for successful, degraded, sensor-failed, and storage-failed cycles.
- Update `README.md`, `SPEC.md`, and this milestone's implementation status.

Collection outcome policy:
- All configured sensors read successfully and the batch write succeeds: `success`.
- At least one sensor fails, but available readings are written successfully:
  `degraded`.
- All sensors fail, or the batch storage write fails: `failed`.
- A cycle with no readings must not issue an empty storage write.
- Per-sensor failures must retain enough context for structured logging and later health
  and telemetry work.

Suggested pull request title:
```text
refactor(collector): collect generic sensor batches
```

Review focus:
- Confirm adding another file-backed metric does not require application-layer changes.
- Confirm partial sensor failures preserve valid readings and produce a degraded result.
- Confirm storage failures cannot be reported as successful collection cycles.
- Confirm timestamps remain timezone-aware UTC values and the persisted metric schema is
  unchanged.

Out of scope for these pull requests:
- Extracting the HTTP server or Prometheus metrics from `main.py`.
- Adding `/live` or `/ready` endpoints.
- Adding retries, buffering, new services, or additional host metrics.

Implementation status:
- `SensorSource.read_all()` now reads every configured file-backed sensor without
  application-layer sensor-specific calls.
- Valid readings survive individual sensor failures and are submitted through one
  `MetricsStorage.write_batch()` call per cycle.
- Collection results explicitly report `success`, `degraded`, or `failed`, with
  per-sensor failure context and no empty storage writes.
- Existing InfluxDB measurement names, tags, UTC timestamps, and Prometheus gauges remain
  compatible.
- Unit tests cover generic reads, partial and total sensor failures, batch writes, and
  storage failures.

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

### Milestone 4 Delivery Plan
Deliver this milestone through two sequential pull requests. The HTTP extraction is a
behavior-preserving boundary change; collection telemetry follows after that adapter is
established.

#### Pull Request 1: Extract The Collector HTTP Server
Suggested branch: `refactor/extract-http-server`

Scope:
- Move the existing `/health` and `/metrics` request handling into
  `infrastructure/http_server.py`.
- Give the HTTP adapter explicit start and stop lifecycle methods while keeping its
  background thread daemonized.
- Inject the existing Prometheus renderer so metric definitions remain outside the HTTP
  adapter.
- Add socket-free unit tests for route responses and server lifecycle.
- Keep `main.py` responsible for constructing and starting the adapter.

Compatibility requirements:
- Preserve the static `/health` response and existing `/metrics` registry output.
- Keep the collector bound to the configured port on all interfaces.
- Do not change collection behavior, Prometheus metric names, or health semantics.

Out of scope:
- Moving Prometheus instruments out of `main.py`.
- Removing the storage write monkey-patch.
- Adding collection outcome or error metrics.
- Adding `/live`, `/ready`, or stateful health reporting.

Suggested pull request title:
```text
refactor(http): extract collector HTTP server
```

Implementation status:
- `CollectorHttpServer` owns request handling, background serving, and shutdown.
- `main.py` injects the existing Prometheus registry renderer and retains current metric
  tracking behavior.
- Unit tests cover `/health`, `/metrics`, unknown paths, and lifecycle without opening a
  network socket.

#### Pull Request 2: Add Explicit Collection Telemetry
Suggested branch: `feat/record-collection-telemetry`

Scope:
- Add a typed application-facing telemetry port for completed collection cycles.
- Move Prometheus instruments into `infrastructure/prometheus_metrics.py`.
- Remove the storage write monkey-patch from `main.py`.
- Record collection outcomes, durations, last-success time, written reading counts,
  per-sensor read errors, and storage write errors.
- Preserve the existing CPU temperature and frequency gauges.
- Use structured collection and adapter log events without including secrets.
- Add application and Prometheus adapter unit tests and update metric documentation.

Suggested pull request title:
```text
feat(telemetry): record collection outcomes
```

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
Use milestones to track delivery order. The numbers below are roadmap order, not
necessarily GitHub issue numbers:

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
