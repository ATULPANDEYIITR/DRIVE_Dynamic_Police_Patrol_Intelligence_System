import unittest

from drive.planner import ValidationError, build_plan, validate_request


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


if __name__ == "__main__":
    unittest.main()
