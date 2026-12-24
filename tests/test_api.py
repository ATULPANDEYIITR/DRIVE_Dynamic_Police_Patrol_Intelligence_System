import json
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from drive.data import analytics
from drive.server import create_server, dispatch


class ApiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = create_server("127.0.0.1", 0)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def get_json(self, path):
        with urlopen(self.base + path, timeout=3) as response:
            return response.status, json.loads(response.read())

    def post_json(self, path, payload):
        request = Request(
            self.base + path,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=3) as response:
                return response.status, json.loads(response.read())
        except HTTPError as error:
            return error.code, json.loads(error.read())

    def test_health_endpoint(self):
        status, body = self.get_json("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(body["status"], "ok")
        self.assertFalse(body["live_data_connected"])

    def test_overview_has_aggregate_data_only(self):
        status, body = self.get_json("/api/overview")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["zones"]), 8)
        self.assertFalse(body["live_data_connected"])
        self.assertIn("totals", body)

    def test_analytics_periods_reconcile_to_daily_total(self):
        result = analytics()
        self.assertEqual(result["total_calls"], 101)
        self.assertEqual(sum(row["calls"] for row in result["periods"]), 101)
        self.assertEqual(sum(row["total_calls"] for row in result["zones"]), 101)

    def test_analytics_endpoint(self):
        status, body = self.get_json("/api/analytics")
        self.assertEqual(status, 200)
        self.assertEqual(body["total_calls"], 101)

    def test_scenario_catalog_endpoint(self):
        status, body = self.get_json("/api/scenarios")
        self.assertEqual(status, 200)
        self.assertEqual(len(body["scenarios"]), 5)

    def test_plan_endpoint(self):
        status, body = self.post_json("/api/plan", {"max_assignments": 2})
        self.assertEqual(status, 200)
        self.assertEqual(body["summary"]["assignments_created"], 2)

    def test_scenario_comparison_endpoint(self):
        status, body = self.post_json("/api/scenarios/compare", {"scenarios": ["baseline", "coverage_priority"]})
        self.assertEqual(status, 200)
        self.assertEqual(body["scenario_count"], 2)

    def test_invalid_scenario_comparison_returns_400(self):
        status, body = self.post_json("/api/scenarios/compare", {"scenarios": ["baseline", "unknown"]})
        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_invalid_plan_returns_400(self):
        status, body = self.post_json("/api/plan", {"max_assignments": 99})
        self.assertEqual(status, 400)
        self.assertIn("error", body)

    def test_unknown_api_route_returns_404(self):
        request = Request(self.base + "/api/not-a-route")
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 404)

    def test_malformed_json_returns_400(self):
        request = Request(
            self.base + "/api/plan", data=b"{not-json",
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 400)

    def test_oversized_json_body_returns_413(self):
        request = Request(
            self.base + "/api/plan", data=b" " * 16_385,
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 413)

    def test_missing_content_type_returns_415(self):
        request = Request(self.base + "/api/plan", data=b"{}", method="POST")
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 415)

    def test_unknown_dispatch_path_is_not_found(self):
        status, _content_type, body = dispatch("POST", "/api/admin", {})
        self.assertEqual(status, 404)
        self.assertIn("error", body)

    def test_dashboard_serves_security_headers(self):
        with urlopen(self.base + "/", timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers["X-Frame-Options"], "DENY")
            self.assertEqual(response.headers["X-Content-Type-Options"], "nosniff")
            self.assertIn("Content-Security-Policy", response.headers)


if __name__ == "__main__":
    unittest.main()
