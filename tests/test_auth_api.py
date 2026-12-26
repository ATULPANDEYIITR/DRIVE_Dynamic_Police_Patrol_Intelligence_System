"""HTTP authentication, authorization and CSRF integration tests."""

import json
import tempfile
import threading
import unittest
from http.cookiejar import CookieJar
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, build_opener, HTTPCookieProcessor, urlopen

from drive.auth import hash_password
from drive.server import create_server


class AuthApiIntegrationTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.workspace = tempfile.TemporaryDirectory()
        cls.database_path = str(Path(cls.workspace.name) / "auth-tests.sqlite3")
        cls.password = "DRIVE-Integration-Password-2026!"
        cls.password_hash = hash_password(cls.password)
        cls.server = create_server(
            "127.0.0.1",
            0,
            store_path=cls.database_path,
            auth_password_hash=cls.password_hash,
            auth_username="operator",
            cookie_secure=True,
            public_origin="https://drive.example.test",
            login_rate_limit=5,
            session_ttl=180,
        )
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.base = f"http://127.0.0.1:{cls.server.server_address[1]}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.server.store.close()
        cls.server.auth_manager.clear()
        cls.thread.join(timeout=2)
        cls.workspace.cleanup()

    def setUp(self):
        self.cookies = CookieJar()
        self.client = build_opener(HTTPCookieProcessor(self.cookies))
        self.session_cookie = None

    def request(self, method, path, body=None, headers=None):
        request_headers = dict(headers or {})
        if method == "POST":
            request_headers.setdefault("Origin", "https://drive.example.test")
        if self.session_cookie:
            request_headers.setdefault("Cookie", self.session_cookie)
        if body is not None:
            request_headers.setdefault("Content-Type", "application/json")
            data = json.dumps(body).encode("utf-8")
        else:
            data = None
        request = Request(
            self.base + path,
            data=data,
            headers=request_headers,
            method=method,
        )
        try:
            with self.client.open(request, timeout=3) as response:
                content = response.read()
                result = (response.status, json.loads(content) if content else {}, response.headers)
        except HTTPError as error:
            content = error.read()
            result = (error.code, json.loads(content) if content else {}, error.headers)
        cookie_header = result[2].get("Set-Cookie")
        if cookie_header:
            cookie_value = cookie_header.split(";", 1)[0]
            self.session_cookie = None if cookie_value.endswith("=") else cookie_value
        return result

    def login_token(self):
        status, session, _headers = self.request("GET", "/api/auth/session")
        self.assertEqual(status, 200)
        self.assertTrue(session["auth_required"])
        self.assertFalse(session["authenticated"])
        return session["login_token"]

    def login(self):
        token = self.login_token()
        status, result, headers = self.request(
            "POST",
            "/api/auth/login",
            {"username": "operator", "password": self.password},
            {"Origin": "https://drive.example.test", "X-DRIVE-CSRF": token},
        )
        self.assertEqual(status, 200)
        self.assertEqual(result["role"], "administrator")
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("Secure", headers["Set-Cookie"])
        self.assertIn("SameSite=Strict", headers["Set-Cookie"])
        return result["csrf_token"]

    def test_remote_bind_requires_an_administrator_password_hash(self):
        with self.assertRaises(ValueError):
            create_server(
                "0.0.0.0", 0,
                store_path=Path(self.workspace.name) / "remote-unauthenticated.sqlite3",
            )

    def test_health_and_readiness_remain_public(self):
        for path, key in (("/api/health", "status"), ("/api/ready", "status")):
            status, body, _headers = self.request("GET", path)
            self.assertEqual(status, 200)
            self.assertIn(key, body)

    def test_protected_api_rejects_anonymous_requests(self):
        status, body, _headers = self.request("GET", "/api/overview")
        self.assertEqual(status, 401)
        self.assertTrue(body["auth_required"])

        status, body, _headers = self.request(
            "POST", "/api/plan", {"max_assignments": 1}
        )
        self.assertEqual(status, 401)
        self.assertTrue(body["auth_required"])

    def test_login_and_authenticated_api_access(self):
        csrf = self.login()
        status, session, _headers = self.request("GET", "/api/auth/session")
        self.assertEqual(status, 200)
        self.assertTrue(session["authenticated"])
        self.assertEqual(session["username"], "operator")
        self.assertEqual(session["csrf_token"], csrf)

        status, overview, _headers = self.request("GET", "/api/overview")
        self.assertEqual(status, 200)
        self.assertEqual(len(overview["zones"]), 8)

    def test_authenticated_post_requires_csrf_token(self):
        csrf = self.login()
        status, _body, _headers = self.request(
            "POST", "/api/plan", {"max_assignments": 1}
        )
        self.assertEqual(status, 403)

        status, plan, _headers = self.request(
            "POST",
            "/api/plan",
            {"max_assignments": 1},
            {"X-DRIVE-CSRF": csrf, "Origin": "https://drive.example.test"},
        )
        self.assertEqual(status, 200)
        self.assertEqual(plan["summary"]["assignments_created"], 1)

    def test_bad_origin_is_rejected(self):
        login_token = self.login_token()
        status, body, _headers = self.request(
            "POST",
            "/api/auth/login",
            {"username": "operator", "password": self.password},
            {"Origin": "https://attacker.example", "X-DRIVE-CSRF": login_token},
        )
        self.assertEqual(status, 403)
        self.assertIn("origin", body["error"].lower())

    def test_login_requires_one_time_pre_authentication_token(self):
        status, body, _headers = self.request(
            "POST",
            "/api/auth/login",
            {"username": "operator", "password": self.password},
            {"Origin": "https://drive.example.test", "X-DRIVE-CSRF": "forged"},
        )
        self.assertEqual(status, 403)

    def test_invalid_credentials_return_generic_error(self):
        token = self.login_token()
        status, body, _headers = self.request(
            "POST",
            "/api/auth/login",
            {"username": "operator", "password": "incorrect-password"},
            {"Origin": "https://drive.example.test", "X-DRIVE-CSRF": token},
        )
        self.assertEqual(status, 401)
        self.assertEqual(body["error"], "Invalid username or password.")

    def test_logout_revokes_session_and_clears_cookie(self):
        csrf = self.login()
        status, body, headers = self.request(
            "POST",
            "/api/auth/logout",
            {},
            {"X-DRIVE-CSRF": csrf},
        )
        self.assertEqual(status, 200)
        self.assertTrue(body["logged_out"])
        self.assertIn("Max-Age=0", headers["Set-Cookie"])

        status, _body, _headers = self.request("GET", "/api/overview")
        self.assertEqual(status, 401)

    def test_login_rate_limit_returns_429(self):
        server = create_server(
            "127.0.0.1",
            0,
            store_path=Path(self.workspace.name) / "limited.sqlite3",
            auth_password_hash=self.password_hash,
            auth_username="operator",
            cookie_secure=True,
            public_origin="https://drive.example.test",
            login_rate_limit=1,
        )
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        base = f"http://127.0.0.1:{server.server_address[1]}"
        try:
            token_request = Request(base + "/api/auth/session")
            with urlopen(token_request, timeout=3) as response:
                login_token = json.loads(response.read())["login_token"]
            request = Request(
                base + "/api/auth/login",
                data=json.dumps({"username": "operator", "password": "wrong-password"}).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Origin": "https://drive.example.test",
                    "X-DRIVE-CSRF": login_token,
                },
                method="POST",
            )
            with self.assertRaises(HTTPError) as first:
                urlopen(request, timeout=3)
            self.assertEqual(first.exception.code, 401)

            with urlopen(base + "/api/auth/session", timeout=3) as response:
                next_token = json.loads(response.read())["login_token"]
            limited = Request(
                base + "/api/auth/login",
                data=json.dumps({"username": "operator", "password": "wrong-password"}).encode("utf-8"),
                headers={
                    "Content-Type": "application/json",
                    "Origin": "https://drive.example.test",
                    "X-DRIVE-CSRF": next_token,
                },
                method="POST",
            )
            with self.assertRaises(HTTPError) as second:
                urlopen(limited, timeout=3)
            self.assertEqual(second.exception.code, 429)
            self.assertGreaterEqual(int(second.exception.headers["Retry-After"]), 1)
        finally:
            server.shutdown()
            server.server_close()
            server.store.close()
            server.auth_manager.clear()
            thread.join(timeout=2)


if __name__ == "__main__":
    unittest.main()
