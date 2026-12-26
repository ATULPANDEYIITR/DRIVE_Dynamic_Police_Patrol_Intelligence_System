# HTTP API

All routes are same-origin. Responses use JSON unless noted otherwise. The server is intended for local simulation use. Responses handled by the HTTP application include an `X-Request-ID` header for correlation; query strings and request bodies are not included in response access logs.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Liveness: confirms the HTTP application is running |
| GET | `/api/ready` | Readiness: verifies the SQLite workspace and supported schema |
| GET | `/api/overview` | Aggregate metrics, zones, units and sample activity |
| GET | `/api/analytics` | Synthetic demand distribution by time band and zone |
| GET | `/api/scenarios` | Public catalog of curated simulation cases |
| GET | `/api/simulation-runs?limit=20&offset=0` | List recent saved simulation runs |
| GET | `/api/simulation-runs/{run_id}` | Retrieve one saved immutable run |
| GET | `/api/audit/verify` | Check local result and event hash chain |
| POST | `/api/simulation-runs` | Save a plan or comparison result locally |
| GET | `/api/zones` | Fictional zone records |
| GET | `/api/units` | Fictional unit readiness records |
| GET | `/api/activity` | Fictional non-identifying activity samples |
| POST | `/api/plan` | Generate an advisory plan using exact one-to-one matching |
| POST | `/api/scenarios/compare` | Run a bounded what-if comparison across curated scenarios |

## Create a plan

`POST /api/plan`

```json
{
  "demand_weight": 0.55,
  "coverage_weight": 0.30,
  "travel_weight": 0.15,
  "max_assignments": 4
}
```

Weights must be finite numbers from `0` to `1`; at least one must be greater than zero. The planner normalizes them. `max_assignments` must be an integer from `1` to `8`. Unknown fields are rejected. The result contains assignment explanations, score components and summary metrics.

## Compare scenarios

`POST /api/scenarios/compare`

Uses the same three weights and `max_assignments` fields. An optional `scenarios` array selects between 2 and 5 unique scenario IDs from `GET /api/scenarios`. When omitted, all five curated scenarios are compared: `baseline`, `peak_window`, `coverage_priority`, `travel_sensitivity` and `reduced_capacity`.

The response contains per-scenario normalized weights, assignments, average simulated grid distance, selected-zone coverage gap, total relative score, and sample service volume. Scenario scores are relative to their own assumptions; no scenario is automatically endorsed.

## Persistent simulation workspace

The workspace uses a local SQLite database selected by `DRIVE_DB_PATH` (default `instance/drive.sqlite3`). Run history is local to the machine hosting DRIVE; the API does not synchronize records or expose a multi-user workspace.

`GET /api/health` is a liveness check and does not depend on SQLite. `GET /api/ready` checks that the workspace database can be queried and that its schema version is supported. It returns HTTP `503` with `status: not_ready` when the workspace is unavailable.

Save a plan:

```json
{
  "kind": "plan",
  "title": "Morning baseline",
  "parameters": {
    "demand_weight": 0.55,
    "coverage_weight": 0.30,
    "travel_weight": 0.15,
    "max_assignments": 4
  }
}
```

Save a comparison by setting `kind` to `comparison` and providing the same parameters accepted by `POST /api/scenarios/compare`. The optional title defaults to "Saved plan" or "Saved comparison"; supplied titles must contain 1–80 characters. A successful save returns HTTP `201` with a run ID and sequence number. Saved records are append-only through this API; no update or delete endpoint is provided.

`GET /api/simulation-runs` accepts `limit` from 1–100 and `offset` from 0–100000. `GET /api/simulation-runs/{run_id}` returns the original parameters and complete result snapshot.

`GET /api/audit/verify` recomputes each result checksum and the linked SHA-256 event chain. This can detect record changes and broken links in the local database. It is not a digital signature, external timestamp, tamper-proof log or protection against an actor who can rewrite the entire database.


- `400`: malformed JSON, unsupported fields, unknown scenarios or invalid values.
- `404`: unknown route.
- `413`: request body larger than 16 KiB.
- `415`: POST content type is not `application/json`.
- `429`: a POST request exceeds the configured per-client write limit; the response includes `Retry-After`.
- `503`: local SQLite workspace is unavailable or cannot be verified, or the bounded HTTP worker pool is full.

No endpoint dispatches a unit, connects to live data, or sends information to an external service. Only an explicit workspace save persists a synthetic planning result.
