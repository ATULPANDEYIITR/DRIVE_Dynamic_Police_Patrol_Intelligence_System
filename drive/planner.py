"""Explainable zone-level assignment logic for the DRIVE sandbox."""

from datetime import datetime, timezone
import math

from .data import units, zones


class ValidationError(ValueError):
    """Raised when a plan request contains invalid or unsupported input."""


DEFAULTS = {
    "demand_weight": 0.55,
    "coverage_weight": 0.30,
    "travel_weight": 0.15,
    "max_assignments": 4,
}
ALLOWED_FIELDS = frozenset(DEFAULTS)


def validate_request(payload):
    if not isinstance(payload, dict):
        raise ValidationError("Request body must be a JSON object.")
    unexpected = set(payload) - ALLOWED_FIELDS
    if unexpected:
        raise ValidationError("Unsupported field(s): " + ", ".join(sorted(unexpected)))

    clean = dict(DEFAULTS)
    for key in ("demand_weight", "coverage_weight", "travel_weight"):
        value = payload.get(key, DEFAULTS[key])
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValidationError(f"{key} must be a number between 0 and 1.")
        if not math.isfinite(value) or value < 0 or value > 1:
            raise ValidationError(f"{key} must be a finite number between 0 and 1.")
        clean[key] = float(value)
    if sum(clean[key] for key in ("demand_weight", "coverage_weight", "travel_weight")) <= 0:
        raise ValidationError("At least one planning weight must be greater than zero.")

    count = payload.get("max_assignments", DEFAULTS["max_assignments"])
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= 8:
        raise ValidationError("max_assignments must be an integer from 1 to 8.")
    clean["max_assignments"] = count
    return clean


def _distance(unit, zone):
    return math.hypot(unit["x"] - zone["x"], unit["y"] - zone["y"])


def build_plan(payload=None):
    """Create deterministic, advisory assignments from aggregate synthetic inputs.

    The score is a transparent prioritisation aid, not a risk or crime prediction.
    Each available unit and each zone can appear at most once in a plan.
    """
    request = validate_request({} if payload is None else payload)
    weight_total = sum(request[key] for key in ("demand_weight", "coverage_weight", "travel_weight"))
    weights = {
        "demand": request["demand_weight"] / weight_total,
        "coverage": request["coverage_weight"] / weight_total,
        "travel": request["travel_weight"] / weight_total,
    }

    zone_rows = zones()
    available_units = [unit for unit in units() if unit["status"] == "Available"]
    max_calls = max(zone["calls_24h"] for zone in zone_rows)
    max_active = max(1, max(zone["active_calls"] for zone in zone_rows))
    max_distance = math.hypot(100, 100)

    candidates = []
    for unit in available_units:
        for zone in zone_rows:
            demand = 0.65 * (zone["calls_24h"] / max_calls) + 0.35 * (zone["active_calls"] / max_active)
            coverage_gap = 1.0 - zone["coverage"]
            distance = _distance(unit, zone)
            proximity = 1.0 - min(distance / max_distance, 1.0)
            raw_score = (
                weights["demand"] * demand
                + weights["coverage"] * coverage_gap
                + weights["travel"] * proximity
                - 0.08 * unit["shift_load"]
            )
            score = max(0.0, min(100.0, raw_score * 100))
            reasons = []
            if demand >= 0.65:
                reasons.append("Higher aggregate service demand")
            if coverage_gap >= 0.35:
                reasons.append("Coverage gap in this zone")
            if distance <= 42:
                reasons.append("Closer travel from unit position")
            if unit["shift_load"] >= 0.5:
                reasons.append("Reduced shift-load preference applied")
            if not reasons:
                reasons.append("Balanced demand, coverage and travel factors")
            candidates.append({
                "unit": unit,
                "zone": zone,
                "score": round(score, 1),
                "distance": round(distance, 1),
                "demand_component": round(demand * 100, 1),
                "coverage_gap_component": round(coverage_gap * 100, 1),
                "proximity_component": round(proximity * 100, 1),
                "reasons": reasons,
            })

    candidates.sort(key=lambda row: (-row["score"], row["unit"]["id"], row["zone"]["id"]))
    used_units = set()
    used_zones = set()
    assignments = []
    target = min(request["max_assignments"], len(available_units), len(zone_rows))
    for row in candidates:
        unit = row["unit"]
        zone = row["zone"]
        if unit["id"] in used_units or zone["id"] in used_zones:
            continue
        assignments.append({
            "unit_id": unit["id"],
            "callsign": unit["callsign"],
            "zone_id": zone["id"],
            "zone_name": zone["name"],
            "sector": zone["sector"],
            "score": row["score"],
            "estimated_distance_units": row["distance"],
            "reasons": row["reasons"],
            "components": {
                "aggregate_demand": row["demand_component"],
                "coverage_gap": row["coverage_gap_component"],
                "proximity": row["proximity_component"],
            },
        })
        used_units.add(unit["id"])
        used_zones.add(zone["id"])
        if len(assignments) == target:
            break

    return {
        "plan_id": "SIM-PLAN-001",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "SIMULATION",
        "advisory_only": True,
        "weights": {key: round(value, 3) for key, value in weights.items()},
        "assignments": assignments,
        "summary": {
            "assignments_created": len(assignments),
            "available_units_considered": len(available_units),
            "zones_considered": len(zone_rows),
            "unassigned_units": len(available_units) - len(assignments),
        },
        "method": "Greedy, deterministic matching over aggregate demand, coverage gap, proximity and shift load.",
        "limitations": [
            "Synthetic inputs only; not connected to live systems.",
            "Scores rank planning options and do not predict crime or individual behaviour.",
            "A trained human reviewer must assess context before any operational use.",
        ],
    }
