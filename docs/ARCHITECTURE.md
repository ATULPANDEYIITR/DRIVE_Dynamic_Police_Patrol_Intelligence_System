# Architecture

## Overview

DRIVE is a dependency-free, local-first simulator. A small Python HTTP server serves the static browser client and a JSON API. The planner consumes a deterministic fictional dataset and produces advisory unit-to-zone assignments.

```text
Browser dashboard (HTML / CSS / JavaScript)
                 |
          same-origin HTTP
                 |
       Python standard-library server
          /                 \\
    Read-only API         Plan API
       |                    |
 Synthetic data       Input validation
       |                    |
 Time-band analytics   Exact DP matching
       |                    |
       +----------- Scenario comparison
                            |
                    Advisory assignments
                            |
                Explicit workspace save
                            |
            SQLite + SHA-256 event chain
```

## Components

- `drive/data.py`: fictional zones, unit readiness and anonymized activity examples.
- `drive/planner.py`: numeric validation, normalized factor weighting, exact bitmask dynamic-programming matching and explanatory reasons.
- `drive/scenarios.py`: five fixed sensitivity cases, request validation and scenario-level metrics.
- `drive/data.py`: fictional time-band distribution and zone aggregates for time-of-day analytics.
- `drive/server.py`: static-file allowlist, bounded JSON requests, JSON API and HTTP security headers.
- `drive/store.py`: append-only local SQLite snapshots, result checksums and chained event hashes.
- `web/`: responsive dashboard, SVG grid visualization and accessible planning controls.
- `tests/`: deterministic planner tests and HTTP integration tests.
- `main.cpp`: small C++17 validation target retained from the original repository's CMake structure.

## Planning method

For each available unit and each service zone, the planner computes a relative score from normalized aggregate service-call demand, the zone's coverage gap, simulated proximity and a small shift-load penalty. The user-selected weights are normalized to sum to one. A bitmask dynamic-programming solver finds the maximum-total-score one-to-one matching for the requested assignment count. The state space is bounded by the small synthetic zone catalog (eight zones), and deterministic tie-breaking makes repeated runs reproducible. This avoids the suboptimal choices possible with a greedy local ranking.

The result is a relative ordering aid, not a probability, crime score or dispatch instruction. It does not learn from people or estimate individual behaviour.

## Runtime characteristics

- SQLite is included in Python standard library; no queue, cloud service or third-party runtime dependency is required.
- Synthetic source data is held in read-only module constants and copied before returning it to callers.
- Planning outputs are persisted only after an explicit save action; saved snapshots survive server restarts.
- Saved run rows are append-only through the application API and linked using a local SHA-256 hash chain.
- API payload size is limited to 16 KiB.
- Scenario comparison is limited to five server-defined cases; client-supplied modifier dictionaries are rejected.
- Scenario outputs contain relative metrics only and do not name a winning or operationally preferred scenario.
- The hash chain is a local consistency check, not a signed or independently anchored audit proof.
- Default network binding is `127.0.0.1`.
