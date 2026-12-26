"""HTTP server resource-control and rate-limit integration tests."""

import json
import tempfile
import threading
import unittest
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from drive.server import SlidingWindowRateLimiter, create_server


class SlidingWindowRateLimiterTests(unittest.TestCase):
    def test_limit_and_retry_after_expiry(self):
        limiter = SlidingWindowRateLimiter(max_requests=2, window_seconds=10)
        self.assertEqual(limiter.allow("client-a", now=0), (True, 0))
        self.assertEqual(limiter.allow("client-a", now=1), (True, 0))
        allowed, retry = limiter.allow("client-a", now=2)
        self.assertFalse(allowed)
        self.assertEqual(retry, 8)
        self.assertEqual(limiter.allow("client-a", now=10), (True, 0))

    def test_clients_have_independent_windows(self):
        limiter = SlidingWindowRateLimiter(max_requests=1, window_seconds=10)
        self.assertEqual(limiter.allow("client-a", now=5), (True, 0))
        self.assertFalse(limiter.allow("client-a", now=6)[0])
        self.assertEqual(limiter.allow("client-b", now=6), (True, 0))

    def test_client_table_is_bounded(self):
        limiter = SlidingWindowRateLimiter(max_requests=1, max_clients=1)
        self.assertEqual(limiter.allow("client-a", now=1), (True, 0))
        self.assertFalse(limiter.allow("client-b", now=2)[0])
        self.assertEqual(limiter.allow("client-b", now=61), (True, 0))


class HttpRateLimitTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.database = Path(self.temp.name) / "drive.sqlite3"
        self.server = create_server(
            "127.0.0.1", 0, store_path=self.database, post_rate_limit=1
        )
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.server.store.close()
        self.thread.join(timeout=2)
        self.temp.cleanup()

    def test_extremely_long_content_length_is_rejected_without_internal_error(self):
        request = Request(
            self.base + "/api/plan", data=b"{}",
            headers={
                "Content-Type": "application/json",
                "Content-Length": "9" * 5000,
            },
            method="POST",
        )
        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 413)

    def test_post_routes_return_429_after_configured_limit(self):
        request = Request(
            self.base + "/api/plan", data=b"{}",
            headers={"Content-Type": "application/json"}, method="POST",
        )
        with urlopen(request, timeout=3) as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(len(response.headers["X-Request-ID"]), 24)

        with self.assertRaises(HTTPError) as caught:
            urlopen(request, timeout=3)
        self.assertEqual(caught.exception.code, 429)
        self.assertGreaterEqual(int(caught.exception.headers["Retry-After"]), 1)
        body = json.loads(caught.exception.read())
        self.assertIn("limit exceeded", body["error"].lower())


if __name__ == "__main__":
    unittest.main()
