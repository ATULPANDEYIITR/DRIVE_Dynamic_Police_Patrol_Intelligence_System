import unittest

from drive.planner import ValidationError, build_plan, validate_request
from drive.scenarios import compare_scenarios, list_scenarios


class PlannerTests(unittest.TestCase):
    def test_default_plan_is_advisory_and_populated(self):
        plan = build_plan({})
        self.assertEqual(plan["mode"], "SIMULATION")
        self.assertTrue(plan["advisory_only"])
        self.assertGreater(plan["summary"]["assignments_created"], 0)
        self.assertLessEqual(plan["summary"]["assignments_created"], 4)

    def test_plan_never_reuses_a_unit_or_zone(self):
        assignments = build_plan({"max_assignments": 8})["assignments"]
        unit_ids = [row["unit_id"] for row in assignments]
        zone_ids = [row["zone_id"] for row in assignments]
        self.assertEqual(len(unit_ids), len(set(unit_ids)))
        self.assertEqual(len(zone_ids), len(set(zone_ids)))

    def test_plan_is_deterministic_except_for_timestamp(self):
        first = build_plan({"demand_weight": 0.7, "coverage_weight": 0.2, "travel_weight": 0.1})
        second = build_plan({"demand_weight": 0.7, "coverage_weight": 0.2, "travel_weight": 0.1})
        self.assertEqual(first["assignments"], second["assignments"])

    def test_scores_are_bounded(self):
        for row in build_plan({"max_assignments": 8})["assignments"]:
            self.assertGreaterEqual(row["score"], 0)
            self.assertLessEqual(row["score"], 100)

    def test_weights_are_normalized(self):
        plan = build_plan({"demand_weight": 1, "coverage_weight": 1, "travel_weight": 0})
        self.assertAlmostEqual(sum(plan["weights"].values()), 1.0)

    def test_optimizer_reports_exact_matching_method(self):
        plan = build_plan({"max_assignments": 4})
        self.assertIn("Exact dynamic-programming", plan["method"])
        self.assertEqual(plan["summary"]["assignments_created"], 4)

    def test_scenario_comparison_returns_five_curated_cases(self):
        result = compare_scenarios({"max_assignments": 4})
        self.assertEqual(result["scenario_count"], 5)
        self.assertEqual(len(result["scenarios"]), 5)
        self.assertTrue(result["advisory_only"])

    def test_reduced_capacity_scenario_respects_unavailable_unit(self):
        result = compare_scenarios({"scenarios": ["baseline", "reduced_capacity"], "max_assignments": 4})
        baseline, reduced = result["scenarios"]
        self.assertEqual(baseline["metrics"]["assignments_created"], 4)
        self.assertEqual(reduced["metrics"]["available_units"], 3)
        self.assertEqual(reduced["metrics"]["assignments_created"], 3)
        self.assertNotIn("UNIT-04", [row["unit_id"] for row in reduced["assignments"]])

    def test_scenario_catalog_hides_internal_modifiers(self):
        public = list_scenarios()
        self.assertEqual(len(public), 5)
        self.assertNotIn("demand_multipliers", public[0])

    def test_rejects_non_object(self):
        with self.assertRaises(ValidationError):
            validate_request([])

    def test_rejects_unknown_fields(self):
        with self.assertRaises(ValidationError):
            validate_request({"crime_score": 1})

    def test_rejects_boolean_weight(self):
        with self.assertRaises(ValidationError):
            validate_request({"demand_weight": True})

    def test_rejects_nan_and_out_of_range_weights(self):
        for value in (float("nan"), float("inf"), -0.1, 1.1):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_request({"demand_weight": value})

    def test_rejects_all_zero_weights(self):
        with self.assertRaises(ValidationError):
            validate_request({"demand_weight": 0, "coverage_weight": 0, "travel_weight": 0})

    def test_rejects_invalid_assignment_limit(self):
        for value in (0, 9, True, 1.5, "4"):
            with self.subTest(value=value), self.assertRaises(ValidationError):
                validate_request({"max_assignments": value})

    def test_rejects_unknown_scenario(self):
        with self.assertRaises(ValidationError):
            compare_scenarios({"scenarios": ["baseline", "not-real"]})

    def test_rejects_duplicate_scenario_ids(self):
        with self.assertRaises(ValidationError):
            compare_scenarios({"scenarios": ["baseline", "baseline"]})

    def test_rejects_too_few_scenarios(self):
        with self.assertRaises(ValidationError):
            compare_scenarios({"scenarios": ["baseline"]})

    def test_rejects_scenario_injection_fields(self):
        with self.assertRaises(ValidationError):
            compare_scenarios({"scenarios": ["baseline", "peak_window"], "demand_multipliers": {"Z-01": 100}})


if __name__ == "__main__":
    unittest.main()
