# DRIVE | Dynamic Police Patrol Intelligence System

**An advanced local-first, synthetic-data patrol planning simulator with globally optimized assignments, what-if analytics and human review.**

DRIVE demonstrates how aggregate service demand, zone coverage gaps, unit proximity and shift load can be combined into transparent planning options. It includes a responsive operations dashboard, exact one-to-one assignment optimization, a five-case scenario laboratory, time-band analytics, downloadable reports, a JSON API and a reproducible test/build workflow.

> **Simulation boundary:** DRIVE ships with fictional aggregate data only. It does not connect to live police or emergency systems, identify or track people, score individuals, or dispatch personnel. Its outputs are advisory demonstrations, not operational instructions.

**Runtime:** Python 3.11+ · C++17 validation target · no third-party Python dependencies · synthetic data only

## What is included

- **Operations dashboard:** unit readiness, simulated service-call totals, a coverage index, sample activity and zone-level demand distribution.
- **Illustrative grid map:** fictional zone positions and unit markers. It is not a geographic map and contains no real coordinates.
- **Dynamic planning controls:** adjust aggregate-demand, coverage-gap and travel-proximity weights, then generate advisory assignments.
- **Globally optimal assignments:** bounded bitmask dynamic programming selects the maximum-total-score one-to-one unit/zone matching, with deterministic tie-breaking.
- **Scenario laboratory:** compare baseline, peak service volume, coverage priority, travel sensitivity and reduced-capacity cases using the same planning inputs.
- **Time-band analytics:** inspect a synthetic morning/afternoon/evening/overnight distribution that reconciles to the 24-hour sample total.
- **Portable reports:** export scenario comparisons as JSON or CSV from the dashboard.
- **Persistent workspace:** explicitly save plan/comparison snapshots to local SQLite, replay them after restart, browse the last 20 runs and verify an append-only SHA-256 event chain.
- **Explainable results:** each assignment includes a relative score, component values and human-readable reasons.
- **Input validation:** finite numeric weights, supported fields only, bounded assignment count and a request-body size limit.
- **Local-first runtime:** Python standard library only, SQLite persistence, no external API and no third-party runtime package.
- **Operations toolkit:** verified SQLite backup/restore, SHA-256 event-chain verification, owner-only database permissions on POSIX systems, and online backups using SQLite's backup API.
- **HTTP resilience:** bounded request concurrency, configurable per-client write rate limits, request timeouts, request IDs and structured response logs.
- **Delivery quality:** 77 Python unit, HTTP integration, persistence, maintenance and frontend contract tests, a C++17 validation target, GitHub Actions CI and a hardened local Docker Compose example.

## Quick start

### Requirements

- Python 3.11 or newer.
- Optional: CMake 3.20+ and a C++17 compiler for the C++ validation target.
- Optional: Docker Engine and Docker Compose plugin.

No Python package installation is required.

### Run the application

```bash
python main.py
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000).

The application binds to `127.0.0.1` by default. Stop it with `Ctrl+C`.

## How to use the simulator

1. Review the synthetic unit-readiness, service-demand and zone-coverage panels.
2. Open **Dynamic patrol planner**.
3. Set the relative priority for aggregate demand, coverage gap and travel proximity. The server normalizes the weights.
4. Select the maximum number of assignments and generate a simulation plan.
5. Review each suggested unit/zone pair, its score components and explanation.
6. Use **Mark reviewed locally** to acknowledge that the result was examined in the current page. This control does not dispatch a unit or create a persistent approval record.
7. Choose **Save to workspace** or **Save comparison** to explicitly store the synthetic result on this machine.
8. Open **Run history** to replay a saved result or run **Verify integrity** to check the local hash chain.
9. Open **Scenario laboratory** to compare all five what-if cases, inspect allocation trade-offs, and export the comparison as JSON or CSV.
10. Review **Demand by time band** for the fictional distribution across four six-hour bands.

The optimizer evaluates the bounded assignment space globally rather than making locally greedy choices. Scenario modifiers are a fixed server-side catalog; clients cannot inject arbitrary demand multipliers or mark units unavailable. Scores are relative planning criteria, not probabilities, crime-risk estimates or forecasts. A human must assess context before interpreting any result.

## Configuration

The server reads these process environment variables:

| Variable | Default | Description |
|---|---|---|
| `DRIVE_HOST` | `127.0.0.1` | HTTP bind address |
| `DRIVE_PORT` | `8000` | TCP port, from 1 to 65535 |
| `DRIVE_ALLOW_REMOTE` | `0` | Explicit opt-in required for a non-loopback address |
| `DRIVE_DB_PATH` | `instance/drive.sqlite3` | Local SQLite workspace file path |
| `DRIVE_MAX_WORKERS` | `32` | Maximum concurrent HTTP request workers (1–256) |
| `DRIVE_REQUEST_TIMEOUT` | `10` | Socket timeout in seconds |
| `DRIVE_POST_RATE_LIMIT` | `120` | State-changing API requests per client per 60-second window (1–10000) |

See [`.env.example`](.env.example) for the reference configuration. The server uses only the Python standard library and does not automatically load `.env` files.

For a non-loopback bind, set `DRIVE_ALLOW_REMOTE=1` only behind an authenticated, access-controlled private network. This demo has no authentication and must not be exposed directly to the public internet.

## API

All endpoints are same-origin and return JSON except the static dashboard assets.

| Method | Path | Description |
|---|---|---|
| `GET` | `/api/health` | Application liveness |
| `GET` | `/api/ready` | SQLite workspace readiness |
| `GET` | `/api/overview` | Aggregate metrics, zones, units and activity |
| `GET` | `/api/analytics` | Synthetic demand distribution by time band and zone |
| `GET` | `/api/scenarios` | Public catalog of curated what-if cases |
| `GET` | `/api/simulation-runs?limit=20` | List recent locally saved runs (maximum 100 per page) |
| `GET` | `/api/simulation-runs/{run_id}` | Retrieve a saved immutable run for replay |
| `GET` | `/api/audit/verify` | Verify local event-chain consistency |
| `POST` | `/api/simulation-runs` | Explicitly save a plan or comparison snapshot |
| `GET` | `/api/zones` | Fictional zone records |
| `GET` | `/api/units` | Fictional unit readiness |
| `GET` | `/api/activity` | Synthetic non-identifying sample events |
| `POST` | `/api/plan` | Generate globally optimized advisory assignments |
| `POST` | `/api/scenarios/compare` | Compare 2–5 curated what-if scenarios |

Example request:

```json
{
  "demand_weight": 0.55,
  "coverage_weight": 0.30,
  "travel_weight": 0.15,
  "max_assignments": 4
}
```

The three weights must be finite values between `0` and `1`, and at least one must be positive. They are normalized by the planner. `max_assignments` must be an integer between `1` and `8`. Unknown request fields are rejected. Request bodies are limited to 16 KiB.

To compare cases, send the planning weights and assignment cap to `POST /api/scenarios/compare`. Omit `scenarios` to run all five curated cases, or provide a list of 2–5 unique IDs returned by `GET /api/scenarios`. The result includes per-case assignments, normalized weights, selected-zone sample calls, average grid distance and average coverage gap. Scores are scenario-specific and must not be treated as directly comparable predictions.

See [API documentation](docs/API.md) for the response shape and errors.

## Architecture

```text
web/ (HTML, CSS, JavaScript)
          |
     same-origin HTTP
          |
drive/server.py (Python HTTP server)
       /               \\
read-only API         POST /api/plan + /api/scenarios/compare
    |                       |
drive/data.py         drive/planner.py
synthetic records     validation + scoring
                            |
                     advisory assignments
```

| Path | Responsibility |
|---|---|
| `main.py` | Application entry point |
| `drive/data.py` | Fictional zones, units, activity and time-band analytics |
| `drive/planner.py` | Input validation and exact one-to-one matching optimizer |
| `drive/scenarios.py` | Fixed scenario catalog and bounded what-if comparison |
| `drive/store.py` | Local SQLite run history and hash-chain verification |
| `drive/maintenance.py` | Workspace backup, verification and safe restore commands |
| `drive/server.py` | HTTP routes, static assets and security headers |
| `web/` | Responsive dashboard and interactive simulation controls |
| `tests/` | Planner unit tests and HTTP integration tests |
| `main.cpp` | C++17 core validation smoke test |
| `docs/` | Architecture, API, safety and deployment notes |

Read [Architecture](docs/ARCHITECTURE.md) for the scoring method and runtime details.

## Tests and build

Run the Python checks:

```bash
python -m compileall -q drive main.py tests
python -m unittest discover -v
```

Validate the browser JavaScript when Node.js is available:

```bash
node --check web/app.js
```

Build and run the C++17 smoke test:

```bash
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

GitHub Actions runs Python tests on Python 3.11, 3.12 and 3.13, JavaScript syntax validation on Node.js 22, and the C++17 build/CTest job.

## Workspace maintenance

Back up the active file-based SQLite workspace while DRIVE is running:

```bash
python -m drive.maintenance --database instance/drive.sqlite3 backup --output backups/drive-backup.sqlite3
python -m drive.maintenance verify backups/drive-backup.sqlite3
```

Restore only after stopping DRIVE. Existing databases are never replaced unless `--overwrite` is supplied; an automatic pre-restore backup is created before replacement:

```bash
python -m drive.maintenance --database instance/drive.sqlite3 restore backups/drive-backup.sqlite3 --overwrite
```

The verification command checks SQLite integrity, schema compatibility, result checksums and the full local event chain. It does not provide a signed or externally anchored audit. Copy verified backups to a separate protected storage location. `:memory:` databases cannot be backed up through this file-maintenance CLI.

## Docker Compose

```bash
docker compose -f compose.yaml up --build
```

Open [http://127.0.0.1:8000](http://127.0.0.1:8000). The container uses a non-root user, a read-only root filesystem, dropped Linux capabilities and a loopback-only host port mapping. Stop with:

```bash
docker compose -f compose.yaml down
```

See [Deployment](docs/DEPLOYMENT.md) for network and environment details.

## Security, privacy and responsible use

DRIVE deliberately excludes person-level scoring, identity recognition, tracking, predictive policing and autonomous dispatch. All source data is fictional and aggregate. Only explicitly saved simulation parameters and results are persisted in a local SQLite file; nothing is transmitted to external services. The server uses a static-file allowlist, same-origin API, request-size limit, bounded request workers, per-client write rate limiting, socket timeouts, request IDs and defensive response headers. On POSIX systems the workspace database file is restricted to owner read/write permissions. HTTP response logs contain the request ID, method, path, status and duration; they omit query strings and request bodies.

**This is not an operational policing product.** The included server has no authentication, authorization, TLS termination, audit storage or production observability. Do not connect it to live feeds or expose it to public networks. Any real-world adaptation would require a separate legal, privacy, human-rights, security and independent validation process.

- [Safety and privacy boundaries](docs/SAFETY_AND_PRIVACY.md)
- [Security policy](SECURITY.md)
- [Contributing guide](CONTRIBUTING.md)

## Project status

Version `1.3.0` adds verified workspace maintenance and bounded HTTP operations to the local simulation workspace. DRIVE remains a self-contained demonstration for software prototyping, synthetic-data experimentation and review of transparent allocation trade-offs. It is not certified for operational use.
