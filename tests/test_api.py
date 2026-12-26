import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from drive.data import analytics
from drive.server import create_server, dispatch
from drive.store import StoreError


class ApiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = tempfile.TemporaryDirectory()
        cls.database_path = str(Path(cls.workspace.name) / "drive-tests.sqlite3")
        cls.server = create_server("127.0.0.1", 0, store_path=cls.database_path)
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)
        cls.workspace.cleanup()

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

    def test_liveness_and_database_readiness_are_distinct(self):
        status, health = self.get_json("/api/health")
        self.assertEqual(status, 200)
        self.assertEqual(health["status"], "ok")

        status, readiness = self.get_json("/api/ready")
        self.assertEqual(status, 200)
        self.assertEqual(readiness["status"], "ready")
        self.assertEqual(readiness["workspace"]["status"], "available")

        class UnavailableStore:
            def check_ready(self):
                raise StoreError("workspace unavailable")

        status, _content_type, body = dispatch(
            "GET", "/api/ready", store=UnavailableStore()
        )
        self.assertEqual(status, 503)
        self.assertEqual(body["status"], "not_ready")
        self.assertEqual(body["workspace"]["status"], "unavailable")

    def test_save_and_replay_plan_run(self):
        status, saved = self.post_json("/api/simulation-runs", {
            "kind": "plan",
            "title": "  Morning   baseline  ",
            "parameters": {"max_assignments": 2},
        })
        self.assertEqual(status, 201)
        run_id = saved["run"]["run_id"]
        self.assertEqual(saved["run"]["title"], "Morning baseline")

        status, detail = self.get_json(f"/api/simulation-runs/{run_id}")
        self.assertEqual(status, 200)
        self.assertEqual(detail["run"]["run_type"], "plan")
        self.assertEqual(detail["run"]["result"]["summary"]["assignments_created"], 2)
        self.assertEqual(detail["run"]["parameters"], {"max_assignments": 2})

    def test_history_and_audit_endpoints(self):
        _status, before = self.get_json("/api/simulation-runs?limit=1")
        previous_count = before["total"]
        previous_hash = before["runs"][0]["event_hash"] if before["runs"] else "0" * 64
        first_status, first = self.post_json("/api/simulation-runs", {
            "kind": "plan", "title": "Plan A", "parameters": {},
        })
        second_status, second = self.post_json("/api/simulation-runs", {
            "kind": "comparison", "title": "Compare B",
            "parameters": {"scenarios": ["baseline", "reduced_capacity"]},
        })
        self.assertEqual((first_status, second_status), (201, 201))
        status, history = self.get_json("/api/simulation-runs?limit=1")
        self.assertEqual(status, 200)
        self.assertEqual(history["total"], previous_count + 2)
        self.assertEqual(history["runs"][0]["run_id"], second["run"]["run_id"])
        self.assertEqual(history["runs"][0]["run_type"], "comparison")
        status, audit = self.get_json("/api/audit/verify")
        self.assertEqual(status, 200)
        self.assertTrue(audit["valid"])
        self.assertEqual(audit["checked_events"], previous_count + 2)
        self.assertEqual(first["run"]["previous_hash"], previous_hash)
        self.assertEqual(second["run"]["previous_hash"], first["run"]["event_hash"])

    def test_invalid_saved_run_payload_returns_400(self):
        cases = [
            {"kind": "unknown", "parameters": {}},
            {"kind": "plan", "parameters": []},
            {"kind": "plan", "title": "x" * 81, "parameters": {}},
            {"kind": "plan", "parameters": {}, "unexpected": True},
        ]
        for payload in cases:
            with self.subTest(payload=payload):
                status, body = self.post_json("/api/simulation-runs", payload)
                self.assertEqual(status, 400)
                self.assertIn("error", body)

    def test_missing_saved_run_returns_404(self):
        request = Request(self.base + "/api/simulation-runs/00000000-0000-4000-8000-000000000000")
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 404)

    def test_history_query_is_bounded(self):
        request = Request(self.base + "/api/simulation-runs?limit=1000")
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 400)

    def test_unsaved_plan_does_not_create_history_record(self):
        _status, before = self.get_json("/api/simulation-runs?limit=1")
        status, _plan = self.post_json("/api/plan", {"max_assignments": 1})
        _status, after = self.get_json("/api/simulation-runs?limit=1")
        self.assertEqual(status, 200)
        self.assertEqual(after["total"], before["total"])

    def test_history_store_failure_returns_503(self):
        class UnavailableStore:
            def list_runs(self, _limit, _offset):
                raise StoreError("unavailable")

        status, _content_type, body = dispatch(
            "GET", "/api/simulation-runs", store=UnavailableStore()
        )
        self.assertEqual(status, 503)
        self.assertIn("error", body)

    def test_workspace_has_no_update_or_delete_dispatch_routes(self):
        for method in ("PUT", "PATCH", "DELETE"):
            with self.subTest(method=method):
                status, _content_type, _body = dispatch(
                    method, "/api/simulation-runs", {}
                )
                self.assertEqual(status, 404)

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
