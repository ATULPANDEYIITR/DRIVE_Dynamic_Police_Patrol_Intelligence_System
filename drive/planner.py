"""Explainable, globally optimal zone-level assignment logic for DRIVE."""

from datetime import datetime, timezone
from functools import lru_cache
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


def _optimal_matching(available_units, zone_rows, candidate_rows, target):
    """Return the maximum-score one-to-one matching using bitmask dynamic programming.

    The configured dataset has at most eight zones, keeping the state space small
    and exact. Deterministic tie-breaking makes repeated simulations reproducible.
    """
    if target == 0:
        return []

    score_lookup = {(row["unit"]["id"], row["zone"]["id"]): row for row in candidate_rows}
    unit_count = len(available_units)
    zone_count = len(zone_rows)

    @lru_cache(maxsize=None)
    def solve(unit_index, remaining, used_zones):
        if remaining == 0:
            return 0.0, ()
        if unit_count - unit_index < remaining:
            return float("-inf"), ()

        best_score, best_pairs = solve(unit_index + 1, remaining, used_zones)
        unit = available_units[unit_index]
        for zone_index in range(zone_count):
            bit = 1 << zone_index
            if used_zones & bit:
                continue
            zone = zone_rows[zone_index]
            row = score_lookup[(unit["id"], zone["id"])]
            tail_score, tail_pairs = solve(unit_index + 1, remaining - 1, used_zones | bit)
            candidate_score = row["score"] + tail_score
            candidate_pairs = ((unit_index, zone_index),) + tail_pairs
            if candidate_score > best_score + 1e-9 or (
                abs(candidate_score - best_score) <= 1e-9 and candidate_pairs < best_pairs
            ):
                best_score, best_pairs = candidate_score, candidate_pairs
        return best_score, best_pairs

    _score, pairs = solve(0, target, 0)
    return [score_lookup[(available_units[u]["id"], zone_rows[z]["id"])] for u, z in pairs]


def build_plan(payload=None, *, scenario=None):
    """Create deterministic advisory assignments from aggregate synthetic inputs.

    Scenario modifiers are internal catalog definitions, never arbitrary client
    multipliers. Each available unit and zone can appear at most once in a plan.
    """
    request = validate_request({} if payload is None else payload)
    config = scenario or {}
    weight_multipliers = config.get("weight_multipliers", {})
    weighted = {
        "demand": request["demand_weight"] * weight_multipliers.get("demand", 1.0),
        "coverage": request["coverage_weight"] * weight_multipliers.get("coverage", 1.0),
        "travel": request["travel_weight"] * weight_multipliers.get("travel", 1.0),
    }
    weight_total = sum(weighted.values())
    if weight_total <= 0:
        raise ValidationError("Scenario weights must contain a positive factor.")
    weights = {key: value / weight_total for key, value in weighted.items()}

    multipliers = config.get("demand_multipliers", {})
    zone_rows = zones()
    for zone in zone_rows:
        multiplier = multipliers.get(zone["id"], 1.0)
        zone["calls_24h"] = max(0, round(zone["calls_24h"] * multiplier))
        zone["active_calls"] = max(0, round(zone["active_calls"] * multiplier))

    unavailable = set(config.get("unavailable_unit_ids", ()))
    available_units = [
        unit for unit in units()
        if unit["status"] == "Available" and unit["id"] not in unavailable
    ]
    max_calls = max((zone["calls_24h"] for zone in zone_rows), default=1) or 1
    max_active = max(1, max((zone["active_calls"] for zone in zone_rows), default=0))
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
                "score": round(score, 4),
                "distance": round(distance, 1),
                "demand_component": round(demand * 100, 1),
                "coverage_gap_component": round(coverage_gap * 100, 1),
                "proximity_component": round(proximity * 100, 1),
                "reasons": reasons,
            })

    target = min(request["max_assignments"], len(available_units), len(zone_rows))
    selected = _optimal_matching(available_units, zone_rows, candidates, target)
    assignments = []
    for row in selected:
        unit = row["unit"]
        zone = row["zone"]
        assignments.append({
            "unit_id": unit["id"],
            "callsign": unit["callsign"],
            "zone_id": zone["id"],
            "zone_name": zone["name"],
            "sector": zone["sector"],
            "score": round(row["score"], 1),
            "estimated_distance_units": row["distance"],
            "reasons": row["reasons"],
            "components": {
                "aggregate_demand": row["demand_component"],
                "coverage_gap": row["coverage_gap_component"],
                "proximity": row["proximity_component"],
            },
        })

    average_distance = sum(row["estimated_distance_units"] for row in assignments) / len(assignments) if assignments else 0.0
    average_gap = sum(row["components"]["coverage_gap"] for row in assignments) / len(assignments) if assignments else 0.0
    total_score = sum(row["score"] for row in assignments)
    scenario_id = config.get("id", "baseline")
    return {
        "plan_id": f"SIM-PLAN-{scenario_id.upper().replace('-', '_')}",
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "mode": "SIMULATION",
        "advisory_only": True,
        "scenario_id": scenario_id,
        "weights": {key: round(value, 3) for key, value in weights.items()},
        "assignments": assignments,
        "summary": {
            "assignments_created": len(assignments),
            "available_units_considered": len(available_units),
            "zones_considered": len(zone_rows),
            "unassigned_units": len(available_units) - len(assignments),
            "total_relative_score": round(total_score, 1),
            "average_distance_units": round(average_distance, 1),
            "average_selected_coverage_gap": round(average_gap, 1),
        },
        "method": "Exact dynamic-programming maximum-weight one-to-one matching over aggregate demand, coverage gap, proximity and shift load.",
        "limitations": [
            "Synthetic inputs only; not connected to live systems.",
            "Scores compare planning options and do not predict crime or individual behaviour.",
            "Scenario outputs are sensitivity demonstrations, not forecasts or operational instructions.",
            "A human reviewer must assess context before interpreting any result.",
        ],
    }
