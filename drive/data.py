"""Deterministic, fictional data used by the DRIVE simulation sandbox."""

from copy import deepcopy

_ZONES = [
    {"id": "Z-01", "name": "Central Grid", "sector": "North", "calls_24h": 24, "active_calls": 3, "coverage": 0.42, "x": 18, "y": 24},
    {"id": "Z-02", "name": "River Quarter", "sector": "North", "calls_24h": 19, "active_calls": 2, "coverage": 0.55, "x": 43, "y": 17},
    {"id": "Z-03", "name": "Market Loop", "sector": "East", "calls_24h": 16, "active_calls": 2, "coverage": 0.61, "x": 72, "y": 27},
    {"id": "Z-04", "name": "Civic Park", "sector": "West", "calls_24h": 12, "active_calls": 1, "coverage": 0.73, "x": 20, "y": 62},
    {"id": "Z-05", "name": "Station East", "sector": "East", "calls_24h": 10, "active_calls": 1, "coverage": 0.68, "x": 78, "y": 65},
    {"id": "Z-06", "name": "University Belt", "sector": "South", "calls_24h": 8, "active_calls": 1, "coverage": 0.81, "x": 48, "y": 78},
    {"id": "Z-07", "name": "Industrial Link", "sector": "South", "calls_24h": 7, "active_calls": 0, "coverage": 0.87, "x": 82, "y": 86},
    {"id": "Z-08", "name": "Garden Enclave", "sector": "West", "calls_24h": 5, "active_calls": 0, "coverage": 0.91, "x": 12, "y": 87},
]

_UNITS = [
    {"id": "UNIT-01", "callsign": "Alpha 01", "status": "Available", "home_zone": "Z-01", "x": 12, "y": 18, "shift_load": 0.36},
    {"id": "UNIT-02", "callsign": "Bravo 02", "status": "Available", "home_zone": "Z-03", "x": 78, "y": 22, "shift_load": 0.48},
    {"id": "UNIT-03", "callsign": "Charlie 03", "status": "Available", "home_zone": "Z-04", "x": 16, "y": 68, "shift_load": 0.29},
    {"id": "UNIT-04", "callsign": "Delta 04", "status": "Available", "home_zone": "Z-06", "x": 53, "y": 82, "shift_load": 0.57},
    {"id": "UNIT-05", "callsign": "Echo 05", "status": "Standby", "home_zone": "Z-05", "x": 83, "y": 59, "shift_load": 0.12},
]

_ACTIVITY = [
    {"id": "SIM-2401", "time": "08:42", "type": "Traffic assistance", "zone_id": "Z-01", "priority": "Routine", "status": "Resolved"},
    {"id": "SIM-2402", "time": "08:31", "type": "Road obstruction", "zone_id": "Z-03", "priority": "Elevated", "status": "Assigned"},
    {"id": "SIM-2403", "time": "08:14", "type": "Public assistance", "zone_id": "Z-02", "priority": "Routine", "status": "Resolved"},
    {"id": "SIM-2404", "time": "07:58", "type": "Welfare check", "zone_id": "Z-04", "priority": "Routine", "status": "Queued"},
    {"id": "SIM-2405", "time": "07:43", "type": "Road obstruction", "zone_id": "Z-05", "priority": "Elevated", "status": "Assigned"},
]

# A synthetic distribution of the same 101 fictional daily service requests.
# Each row maps to Morning, Afternoon, Evening and Overnight respectively.
_DEMAND_BY_PERIOD = {
    "Z-01": [5, 6, 8, 5],
    "Z-02": [4, 5, 6, 4],
    "Z-03": [3, 4, 6, 3],
    "Z-04": [3, 3, 4, 2],
    "Z-05": [2, 3, 3, 2],
    "Z-06": [2, 2, 2, 2],
    "Z-07": [1, 2, 2, 2],
    "Z-08": [1, 1, 1, 2],
}
_PERIODS = [
    {"id": "morning", "label": "Morning", "window": "06:00–12:00"},
    {"id": "afternoon", "label": "Afternoon", "window": "12:00–18:00"},
    {"id": "evening", "label": "Evening", "window": "18:00–00:00"},
    {"id": "overnight", "label": "Overnight", "window": "00:00–06:00"},
]


def zones():
    """Return a defensive copy of the fictional zone dataset."""
    return deepcopy(_ZONES)


def units():
    """Return a defensive copy of the fictional patrol-unit dataset."""
    return deepcopy(_UNITS)


def activity():
    """Return fictional, non-identifying activity samples."""
    return deepcopy(_ACTIVITY)


def analytics():
    """Return synthetic time-band totals and zone-level aggregate distributions."""
    zone_profiles = []
    for zone in _ZONES:
        values = list(_DEMAND_BY_PERIOD[zone["id"]])
        zone_profiles.append({
            "zone_id": zone["id"],
            "zone_name": zone["name"],
            "calls_by_period": values,
            "total_calls": sum(values),
        })
    period_rows = []
    for index, period in enumerate(_PERIODS):
        total = sum(values[index] for values in _DEMAND_BY_PERIOD.values())
        period_rows.append({**period, "calls": total})
    return {
        "mode": "SIMULATION",
        "synthetic": True,
        "total_calls": sum(period["calls"] for period in period_rows),
        "periods": period_rows,
        "zones": zone_profiles,
        "notice": "Time bands are a fictional split of the same aggregate 24-hour sample, not observed timestamps.",
    }


def overview():
    zone_rows = zones()
    unit_rows = units()
    total_calls = sum(zone["calls_24h"] for zone in zone_rows)
    weighted_coverage = sum(zone["coverage"] * zone["calls_24h"] for zone in zone_rows) / total_calls
    return {
        "mode": "SIMULATION",
        "live_data_connected": False,
        "totals": {
            "available_units": sum(unit["status"] == "Available" for unit in unit_rows),
            "total_units": len(unit_rows),
            "calls_24h": total_calls,
            "active_calls": sum(zone["active_calls"] for zone in zone_rows),
            "coverage_index": round(weighted_coverage * 100, 1),
            "zones_monitored": len(zone_rows),
        },
        "zones": zone_rows,
        "units": unit_rows,
        "activity": activity(),
        "notice": "All records are fictional and aggregate. No live dispatch or person-level data is used.",
    }
