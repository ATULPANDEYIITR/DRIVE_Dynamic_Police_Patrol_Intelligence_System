# HTTP API

All routes are same-origin. Responses use JSON unless noted otherwise. The server is intended for local simulation use.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/health` | Health and simulation-mode status |
| GET | `/api/overview` | Aggregate metrics, zones, units and sample activity |
| GET | `/api/zones` | Fictional zone records |
| GET | `/api/units` | Fictional unit readiness records |
| GET | `/api/activity` | Fictional non-identifying activity samples |
| POST | `/api/plan` | Generate advisory assignments |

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

Weights must be finite numbers from `0` to `1`; at least one must be greater than zero. The planner normalizes them. `max_assignments` must be an integer from `1` to `8`. Unknown fields are rejected. The result includes the normalized weights, assignments, relative score components, explanatory reasons and limitations.

## Errors

- `400`: malformed JSON, unsupported fields or invalid values.
- `404`: unknown route.
- `413`: request body larger than 16 KiB.
- `500`: unexpected server-side failure; the response does not reveal internal details.

No endpoint dispatches a unit, stores a plan, or connects to an external data source.
