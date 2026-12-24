"""Curated what-if scenarios for synthetic planning sensitivity analysis."""

from datetime import datetime, timezone

from .data import zones
from .planner import DEFAULTS, ValidationError, build_plan, validate_request


SCENARIO_CATALOG = (
    {
        "id": "baseline",
        "name": "Baseline",
        "description": "Current synthetic service-volume and coverage assumptions.",
        "weight_multipliers": {},
        "demand_multipliers": {},
        "unavailable_unit_ids": (),
    },
    {
        "id": "peak_window",
        "name": "Peak service window",
        "description": "Illustrates a higher-volume time band in selected fictional zones.",
        "weight_multipliers": {"demand": 1.1},
        "demand_multipliers": {"Z-01": 1.30, "Z-02": 1.20, "Z-03": 1.15, "Z-04": 1.05},
        "unavailable_unit_ids": (),
    },
    {
        "id": "coverage_priority",
        "name": "Coverage priority",
        "description": "Places more relative emphasis on existing zone coverage gaps.",
        "weight_multipliers": {"demand": 0.85, "coverage": 1.55, "travel": 0.85},
        "demand_multipliers": {},
        "unavailable_unit_ids": (),
    },
    {
        "id": "travel_sensitivity",
        "name": "Travel sensitivity",
        "description": "Places more relative emphasis on simulated grid distance.",
        "weight_multipliers": {"demand": 0.85, "coverage": 0.80, "travel": 1.55},
        "demand_multipliers": {},
        "unavailable_unit_ids": (),
    },
    {
        "id": "reduced_capacity",
        "name": "Reduced capacity",
        "description": "Illustrates the effect of one synthetic unit being unavailable.",
        "weight_multipliers": {},
        "demand_multipliers": {},
        "unavailable_unit_ids": ("UNIT-04",),
    },
)

_SCENARIO_BY_ID = {scenario["id"]: scenario for scenario in SCENARIO_CATALOG}


def list_scenarios():
    """Return the public descriptions without internal simulation modifiers."""
    return [
        {"id": item["id"], "name": item["name"], "description": item["description"]}
        for item in SCENARIO_CATALOG
    ]


def compare_scenarios(payload=None):
    """Run a bounded scenario set using the same input weights and assignment cap."""
    if payload is None:
        payload = {}
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")
    allowed = set(DEFAULTS) | {"scenarios"}
    unexpected = set(payload) - allowed
    if unexpected:
        raise ValidationError("Unsupported field(s): " + ", ".join(sorted(unexpected)))

    base_request = validate_request({key: value for key, value in payload.items() if key in DEFAULTS})
    selected_ids = payload.get("scenarios", [item["id"] for item in SCENARIO_CATALOG])
    if not isinstance(selected_ids, list) or not 2 <= len(selected_ids) <= len(SCENARIO_CATALOG):
        raise ValidationError(f"scenarios must contain between 2 and {len(SCENARIO_CATALOG)} scenario IDs.")
    if any(not isinstance(value, str) for value in selected_ids):
        raise ValidationError("Every scenario ID must be a string.")
    if len(set(selected_ids)) != len(selected_ids):
        raise ValidationError("Scenario IDs must not contain duplicates.")
    unknown = sorted(set(selected_ids) - set(_SCENARIO_BY_ID))
    if unknown:
        raise ValidationError("Unknown scenario ID(s): " + ", ".join(unknown))

    zone_lookup = {zone["id"]: zone for zone in zones()}
    results = []
    for scenario_id in selected_ids:
        config = _SCENARIO_BY_ID[scenario_id]
        plan = build_plan(base_request, scenario=config)
        assignments = plan["assignments"]
        selected_zones = [zone_lookup[row["zone_id"]] for row in assignments]
        demand_multipliers = config["demand_multipliers"]
        selected_sample_calls = sum(
            round(zone["calls_24h"] * demand_multipliers.get(zone["id"], 1.0))
            for zone in selected_zones
        )
        metrics = {
            "assignments_created": len(assignments),
            "available_units": plan["summary"]["available_units_considered"],
            "unassigned_units": plan["summary"]["unassigned_units"],
            "total_relative_score": plan["summary"]["total_relative_score"],
            "average_distance_units": plan["summary"]["average_distance_units"],
            "average_selected_coverage_gap": plan["summary"]["average_selected_coverage_gap"],
            "selected_zone_sample_calls": selected_sample_calls,
        }
        results.append({
            "id": scenario_id,
            "name": config["name"],
            "description": config["description"],
            "weights": plan["weights"],
            "metrics": metrics,
            "assignments": assignments,
            "method": plan["method"],
        })

    return {
        "comparison_id": "SIM-COMPARE-001",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "SIMULATION",
        "advisory_only": True,
        "scenario_count": len(results),
        "scenarios": results,
        "comparison_note": "Scenario scores are relative to their own assumptions. Compare the transparent metrics; there is no universally best or operationally recommended scenario.",
        "limitations": [
            "All values and scenarios are fictional sensitivity cases.",
            "No live demand, crime, identity or location data is used.",
            "Scenario results do not predict events or authorize deployment.",
        ],
    }
