"""Static HTML/CSS/JavaScript contract tests for the dashboard."""

from html.parser import HTMLParser
from pathlib import Path
import unittest


ROOT = Path(__file__).resolve().parents[1]


class DashboardParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.ids = []
        self.scripts = []
        self.stylesheets = []
        self.inline_scripts = 0
        self.inline_handlers = []

    def handle_starttag(self, tag, attrs):
        attributes = dict(attrs)
        if "id" in attributes:
            self.ids.append(attributes["id"])
        if tag == "script":
            self.scripts.append(attributes)
            if "src" not in attributes:
                self.inline_scripts += 1
        if tag == "link" and "stylesheet" in attributes.get("rel", "").lower():
            self.stylesheets.append(attributes.get("href", ""))
        for name in attributes:
            if name.lower().startswith("on"):
                self.inline_handlers.append((tag, name))


class FrontendContractTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = (ROOT / "web" / "index.html").read_text(encoding="utf-8")
        cls.javascript = (ROOT / "web" / "app.js").read_text(encoding="utf-8")
        cls.css = (ROOT / "web" / "styles.css").read_text(encoding="utf-8")
        cls.parser = DashboardParser()
        cls.parser.feed(cls.html)
        cls.parser.close()

    def test_advanced_dashboard_controls_exist_once(self):
        required = {
            "scenario-lab", "scenario-state", "compare-scenarios", "scenario-grid",
            "export-scenario-json", "export-scenario-csv", "time-band-chart",
            "auth-gate", "auth-form", "auth-username", "auth-password",
            "auth-status", "logout-button", "app-shell",
            "run-history", "history-count", "history-list", "refresh-history",
            "verify-history", "audit-status", "save-plan-run", "save-comparison-run",
        }
        for element_id in required:
            with self.subTest(element_id=element_id):
                self.assertEqual(self.parser.ids.count(element_id), 1)

    def test_dashboard_ids_are_unique(self):
        self.assertEqual(len(self.parser.ids), len(set(self.parser.ids)))

    def test_assets_use_same_origin_external_files(self):
        self.assertIn("/app.js", [item.get("src") for item in self.parser.scripts])
        self.assertIn("/styles.css", self.parser.stylesheets)
        self.assertEqual(self.parser.inline_scripts, 0)

    def test_markup_has_no_inline_event_handlers(self):
        self.assertEqual(self.parser.inline_handlers, [])

    def test_frontend_calls_implemented_api_routes(self):
        for route in ("/api/overview", "/api/analytics", "/api/plan", "/api/scenarios/compare", "/api/simulation-runs", "/api/audit/verify"):
            with self.subTest(route=route):
                self.assertIn(route, self.javascript)

    def test_administrator_login_has_no_inline_password_script(self):
        self.assertIn("autocomplete=\"current-password\"", self.html)
        self.assertIn("X-DRIVE-CSRF", self.javascript)
        self.assertIn("/api/auth/session", self.javascript)
        self.assertIn("/api/auth/login", self.javascript)
        self.assertIn("/api/auth/logout", self.javascript)
        self.assertIn(".auth-screen", self.css)
        self.assertNotIn("localStorage", self.javascript)

    def test_workspace_history_markup_and_styles_exist(self):
        self.assertIn("LOCAL WORKSPACE", self.html)
        self.assertIn("Save to workspace", self.html)
        self.assertIn(".history-row", self.css)
        self.assertIn(".audit-valid", self.css)

    def test_workspace_api_actions_are_wired(self):
        for marker in ("loadRunHistory", "verifyHistory", "saveSimulationRun", "openSavedRun"):
            with self.subTest(marker=marker):
                self.assertIn(marker, self.javascript)

    def test_responsive_and_reduced_motion_styles_exist(self):
        self.assertIn("@media(max-width:720px)", self.css)
        self.assertIn("@media(prefers-reduced-motion:reduce)", self.css)
        self.assertIn(".scenario-card", self.css)


if __name__ == "__main__":
    unittest.main()
