# HTTP API

All routes are same-origin. Responses use JSON unless noted otherwise. The server is intended for local simulation use.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Health and simulation-mode status |
| GET | `/api/overview` | Aggregate metrics, zones, units and sample activity |
| GET | `/api/analytics` | Synthetic demand distribution by time band and zone |
| GET | `/api/scenarios` | Public catalog of curated simulation cases |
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

## Errors

- `400`: malformed JSON, unsupported fields, unknown scenarios or invalid values.
- `404`: unknown route.
- `413`: request body larger than 16 KiB.
- `415`: POST content type is not `application/json`.

No endpoint dispatches a unit, stores a plan, or connects to an external data source.
