# AGENTS.md - Project Configuration

## Project Overview
Containerized Raspberry Pi monitoring system. The Python collector reads host metrics,
writes time-series data to InfluxDB, exposes health and Prometheus endpoints, and ships
with a provisioned Grafana dashboard.

## Commands
Run repository-level commands from the repository root unless noted otherwise.

```bash
docker compose config                         # Validate Compose configuration
docker compose up --build -d                  # Build and start the monitoring stack
docker compose ps                             # Inspect service status
docker compose logs -f collector              # Follow collector logs
docker compose down                           # Stop the stack

cd collector
python3 -m compileall src                      # Validate Python syntax
python3 -m pytest                              # Run tests when test dependencies are installed
ruff check .                                   # Run linting when dev dependencies are installed
ruff format --check .                          # Run formatting check when dev dependencies are installed
```

## Project Structure
```text
raspberry_pi_monitor/
├── collector/
│   ├── src/
│   │   ├── application/       # Collection orchestration
│   │   ├── config/            # Pydantic settings and config loading
│   │   ├── domain/            # Entities and ports
│   │   ├── infrastructure/    # Host sensor and InfluxDB adapters
│   │   └── main.py            # Application composition and startup
│   ├── config.yaml            # Collector defaults and sensor configuration
│   ├── Dockerfile
│   └── pyproject.toml
├── grafana/provisioning/      # Provisioned datasource and dashboard
├── docker-compose.yml
├── README.md                  # User-facing setup and operations guide
└── SPEC.md                    # Technical design
```

## Architecture Rules
- Keep domain and application code independent of Docker, InfluxDB client details,
  Grafana, and Raspberry Pi hardware.
- Define external dependencies as typed ports in `collector/src/domain/`.
- Put implementation-specific adapters in `collector/src/infrastructure/`.
- Keep `collector/src/main.py` focused on dependency wiring and process startup.
- Prefer configuration-driven sensors over hardcoded sensor-specific application logic.
- Validate configuration with Pydantic before starting background work.
- Record one collection cycle as a batch where possible.

## Python Conventions
- Follow PEP 8.
- Use type hints for public functions and methods.
- Use built-in generics such as `list[str]` and `dict[str, str]`.
- Prefer `X | None` over `Optional[X]` for new code.
- Use timezone-aware UTC timestamps.
- Use Google-style docstrings for public APIs where behavior is not obvious.
- Keep logging structured and never include secrets.

## Testing Expectations
- Add or update tests for behavior changes.
- Use unit tests for application logic, config validation, and sensor parsing.
- Use integration tests for InfluxDB writes and HTTP health endpoints.
- Do not require Raspberry Pi hardware for the default unit test suite.
- Run syntax validation, linting, formatting checks, and tests before pushing when the
  relevant dev dependencies are available.

## Three-Tier Boundaries
| Always | Ask First | Never |
|--------|-----------|-------|
| Preserve layered boundaries | Add a runtime dependency | Commit `.env` or real credentials |
| Validate external input | Change persisted measurement names or tags | Push directly to `main` |
| Add tests for behavior changes | Change InfluxDB retention or destructive data behavior | Edit generated cache files |
| Keep docs aligned with behavior | Add a new service or major infrastructure component | Log tokens or passwords |

## Git Workflow
- Use a short-lived branch for each focused change:
  `<type>/<short-kebab-case-description>`, such as `docs/add-refactor-plan`.
- Use Conventional Commits for commit subjects and PR titles:
  `<type>[optional scope]: <imperative description>`.
- Common types: `feat`, `fix`, `docs`, `refactor`, `test`, `chore`, `ci`, `build`, `perf`.
- Keep commits independently revertible. Include related tests in the same PR.
- In the PR body, summarize the problem, solution, verification, and linked issue.
- Use a draft PR for early feedback. Delete the topic branch after merge.
- Before pushing, run the applicable checks from the Commands section.

## Documentation
- Update `README.md` when setup, ports, commands, or operator behavior changes.
- Update `SPEC.md` when architecture or data flow changes.
- Keep durable refactor plans and architecture decisions under `docs/`.

## Prohibitions
- Never commit `.env`, credentials, tokens, or passwords.
- Never manually edit `.ruff_cache/`, `__pycache__/`, or other generated files.
- Never use floating production image tags such as `latest` for new services.
- Never silently swallow sensor or storage failures; expose them through logs and metrics.

**IMPORTANT**: Keep changes testable without Raspberry Pi hardware and keep documentation
aligned with the actual runtime behavior.
