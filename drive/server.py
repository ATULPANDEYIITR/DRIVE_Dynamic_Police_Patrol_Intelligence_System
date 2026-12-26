"""Bounded, local-first HTTP server for the DRIVE simulation dashboard."""

from collections import deque
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import logging
import math
import os
from pathlib import Path
import re
import secrets
import signal
import threading
import time
from urllib.parse import parse_qs, urlsplit

from . import __version__
from .data import activity, analytics, overview, units, zones
from .planner import ValidationError, build_plan
from .scenarios import compare_scenarios, list_scenarios
from .store import SimulationStore, StoreError

WEB_ROOT = Path(__file__).resolve().parent.parent / "web"
MAX_BODY_BYTES = 16_384
POST_ENDPOINTS = frozenset({"/api/plan", "/api/scenarios/compare", "/api/simulation-runs"})
_RUN_ID_PATTERN = re.compile(r"^[0-9a-f]{8}-[0-9a-f]{4}-[1-8][0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$")
STATIC_FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/favicon.svg": ("favicon.svg", "image/svg+xml"),
}
LOGGER = logging.getLogger("drive.http")


class SlidingWindowRateLimiter:
    """Thread-safe per-client sliding-window limiter for state-changing API calls."""

    def __init__(self, max_requests=120, window_seconds=60, *, max_clients=2048):
        if isinstance(max_requests, bool) or not isinstance(max_requests, int) or max_requests < 1:
            raise ValueError("max_requests must be a positive integer.")
        if isinstance(window_seconds, bool) or not isinstance(window_seconds, (int, float)) or not math.isfinite(window_seconds) or window_seconds <= 0:
            raise ValueError("window_seconds must be a finite positive number.")
        if isinstance(max_clients, bool) or not isinstance(max_clients, int) or max_clients < 1:
            raise ValueError("max_clients must be a positive integer.")
        self.max_requests = max_requests
        self.window_seconds = float(window_seconds)
        self.max_clients = max_clients
        self._events = {}
        self._lock = threading.Lock()

    def allow(self, client_key, *, now=None):
        """Return (allowed, retry_after_seconds) using monotonic time."""
        instant = time.monotonic() if now is None else float(now)
        cutoff = instant - self.window_seconds
        with self._lock:
            bucket = self._events.get(client_key)
            if bucket is None:
                if len(self._events) >= self.max_clients:
                    for stale_key, stale_events in list(self._events.items()):
                        while stale_events and stale_events[0] <= cutoff:
                            stale_events.popleft()
                        if not stale_events:
                            self._events.pop(stale_key, None)
                    if len(self._events) >= self.max_clients:
                        return False, max(1, math.ceil(self.window_seconds))
                bucket = deque()
                self._events[client_key] = bucket
            else:
                while bucket and bucket[0] <= cutoff:
                    bucket.popleft()

            if len(bucket) >= self.max_requests:
                retry_after = max(1, math.ceil(bucket[0] + self.window_seconds - instant))
                return False, retry_after
            bucket.append(instant)
            return True, 0


class BoundedThreadingHTTPServer(ThreadingHTTPServer):
    """Threaded HTTP server with a hard cap on concurrently handled sockets."""

    daemon_threads = False
    block_on_close = True
    request_queue_size = 64

    def __init__(self, server_address, request_handler, *, max_workers=32, request_timeout=10):
        if isinstance(max_workers, bool) or not isinstance(max_workers, int) or not 1 <= max_workers <= 256:
            raise ValueError("max_workers must be an integer between 1 and 256.")
        if isinstance(request_timeout, bool) or not isinstance(request_timeout, (int, float)) or not math.isfinite(request_timeout) or request_timeout <= 0:
            raise ValueError("request_timeout must be a finite positive number.")
        self._worker_slots = threading.BoundedSemaphore(max_workers)
        self.request_timeout = float(request_timeout)
        super().__init__(server_address, request_handler)

    def process_request(self, request, client_address):
        if not self._worker_slots.acquire(blocking=False):
            response = (
                b"HTTP/1.1 503 Service Unavailable\r\n"
                b"Connection: close\r\n"
                b"Content-Type: application/json\r\n"
                b"Content-Length: 27\r\n\r\n"
                b'{"error":"Server is busy."}'
            )
            try:
                request.sendall(response)
            except OSError:
                pass
            finally:
                self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self._worker_slots.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self._worker_slots.release()


def dispatch(method, path, payload=None, *, store=None, query=""):
    """Return (status_code, content_type, body) for an API request."""
    if method == "GET":
        if path == "/api/health":
            return HTTPStatus.OK, "application/json", {
                "status": "ok", "application": "DRIVE", "version": __version__,
                "mode": "SIMULATION", "live_data_connected": False,
            }
        if path == "/api/ready":
            try:
                workspace = (store or SimulationStore()).check_ready()
            except StoreError:
                return HTTPStatus.SERVICE_UNAVAILABLE, "application/json", {
                    "status": "not_ready",
                    "application": "DRIVE",
                    "version": __version__,
                    "mode": "SIMULATION",
                    "workspace": {"status": "unavailable"},
                }
            return HTTPStatus.OK, "application/json", {
                "status": "ready",
                "application": "DRIVE",
                "version": __version__,
                "mode": "SIMULATION",
                "workspace": workspace,
            }
        if path == "/api/overview":
            return HTTPStatus.OK, "application/json", overview()
        if path == "/api/analytics":
            return HTTPStatus.OK, "application/json", analytics()
        if path == "/api/scenarios":
            return HTTPStatus.OK, "application/json", {"scenarios": list_scenarios(), "mode": "SIMULATION"}
        if path == "/api/simulation-runs":
            params = parse_qs(query, keep_blank_values=True)
            if set(params) - {"limit", "offset"} or any(len(values) != 1 for values in params.values()):
                return HTTPStatus.BAD_REQUEST, "application/json", {"error": "Only one limit and offset parameter are supported."}
            try:
                limit = int(params.get("limit", ["20"])[0])
                offset = int(params.get("offset", ["0"])[0])
                return HTTPStatus.OK, "application/json", (store or SimulationStore()).list_runs(limit, offset)
            except (ValueError, TypeError) as exc:
                return HTTPStatus.BAD_REQUEST, "application/json", {"error": str(exc)}
            except StoreError:
                return HTTPStatus.SERVICE_UNAVAILABLE, "application/json", {"error": "Local simulation workspace is unavailable."}
        if path.startswith("/api/simulation-runs/"):
            run_id = path.removeprefix("/api/simulation-runs/")
            if not _RUN_ID_PATTERN.fullmatch(run_id):
                return HTTPStatus.NOT_FOUND, "application/json", {"error": "Saved simulation run not found."}
            try:
                record = (store or SimulationStore()).get_run(run_id)
                if record is None:
                    return HTTPStatus.NOT_FOUND, "application/json", {"error": "Saved simulation run not found."}
                return HTTPStatus.OK, "application/json", {"run": record}
            except StoreError:
                return HTTPStatus.SERVICE_UNAVAILABLE, "application/json", {"error": "Local simulation workspace is unavailable."}
        if path == "/api/audit/verify":
            try:
                return HTTPStatus.OK, "application/json", (store or SimulationStore()).verify_chain()
            except StoreError:
                return HTTPStatus.SERVICE_UNAVAILABLE, "application/json", {"error": "Audit workspace is unavailable."}
        if path == "/api/zones":
            return HTTPStatus.OK, "application/json", {"zones": zones()}
        if path == "/api/units":
            return HTTPStatus.OK, "application/json", {"units": units()}
        if path == "/api/activity":
            return HTTPStatus.OK, "application/json", {"activity": activity()}
    elif method == "POST":
        try:
            if path == "/api/plan":
                return HTTPStatus.OK, "application/json", build_plan(payload)
            if path == "/api/scenarios/compare":
                return HTTPStatus.OK, "application/json", compare_scenarios(payload)
            if path == "/api/simulation-runs":
                if not isinstance(payload, dict):
                    raise ValidationError("Request body must be a JSON object.")
                allowed = {"kind", "title", "parameters"}
                unexpected = set(payload) - allowed
                if unexpected:
                    raise ValidationError("Unsupported field(s): " + ", ".join(sorted(unexpected)))
                kind = payload.get("kind")
                parameters = payload.get("parameters", {})
                if not isinstance(kind, str) or kind not in {"plan", "comparison"}:
                    raise ValidationError("kind must be plan or comparison.")
                if not isinstance(parameters, dict):
                    raise ValidationError("parameters must be a JSON object.")
                result = build_plan(parameters) if kind == "plan" else compare_scenarios(parameters)
                title = payload.get("title")
                if title is None:
                    title = "Saved plan" if kind == "plan" else "Saved comparison"
                saved = (store or SimulationStore()).save_run(kind, title, parameters, result)
                return HTTPStatus.CREATED, "application/json", {"run": saved}
        except (ValidationError, ValueError) as exc:
            return HTTPStatus.BAD_REQUEST, "application/json", {"error": str(exc)}
        except StoreError:
            return HTTPStatus.SERVICE_UNAVAILABLE, "application/json", {"error": "Local simulation workspace is unavailable."}
    return HTTPStatus.NOT_FOUND, "application/json", {"error": "Endpoint not found."}


def make_handler():
    class DriveHandler(BaseHTTPRequestHandler):
        server_version = "DRIVE"
        sys_version = ""

        def setup(self):
            super().setup()
            self.connection.settimeout(self.server.request_timeout)

        def handle(self):
            self.request_id = secrets.token_hex(12)
            self.request_started = time.monotonic()
            super().handle()

        def log_message(self, _format, *_args):
            # Response metadata is emitted as one structured record by _send.
            return

        def _send(self, status, content_type, body, *, cache="no-store", headers=None, head=False):
            if isinstance(body, (dict, list)):
                encoded = json.dumps(body, separators=(",", ":"), ensure_ascii=False, allow_nan=False).encode("utf-8")
            elif isinstance(body, str):
                encoded = body.encode("utf-8")
            else:
                encoded = body
            self.send_response(int(status))
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(encoded)))
            self.send_header("Cache-Control", cache)
            self.send_header("X-Request-ID", self.request_id)
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("Cross-Origin-Resource-Policy", "same-origin")
            self.send_header("X-Permitted-Cross-Domain-Policies", "none")
            self.send_header(
                "Content-Security-Policy",
                "default-src 'self'; script-src 'self'; style-src 'self'; "
                "img-src 'self' data:; connect-src 'self'; object-src 'none'; "
                "base-uri 'none'; frame-ancestors 'none'; form-action 'self'",
            )
            for key, value in (headers or {}).items():
                self.send_header(key, str(value))
            self.end_headers()
            if not head:
                try:
                    self.wfile.write(encoded)
                except (BrokenPipeError, ConnectionResetError):
                    pass
            LOGGER.info(json.dumps({
                "event": "http_response",
                "request_id": self.request_id,
                "method": self.command,
                "path": urlsplit(self.path).path,
                "status": int(status),
                "duration_ms": round((time.monotonic() - self.request_started) * 1000, 2),
            }, separators=(",", ":")))

        def _unexpected_error(self):
            LOGGER.exception("DRIVE request failed (request_id=%s)", self.request_id)
            self._send(
                HTTPStatus.INTERNAL_SERVER_ERROR,
                "application/json",
                {"error": "Internal server error.", "request_id": self.request_id},
            )

        def do_GET(self):
            try:
                parsed = urlsplit(self.path)
                path = parsed.path
                if path.startswith("/api/"):
                    status, content_type, body = dispatch(
                        "GET", path, store=self.server.store, query=parsed.query
                    )
                    self._send(status, content_type, body)
                    return
                static = STATIC_FILES.get(path)
                if static is None:
                    self._send(HTTPStatus.NOT_FOUND, "application/json", {"error": "Resource not found."})
                    return
                filename, content_type = static
                try:
                    content = (WEB_ROOT / filename).read_bytes()
                except OSError:
                    self._send(HTTPStatus.INTERNAL_SERVER_ERROR, "application/json", {"error": "Static application asset is unavailable."})
                    return
                self._send(HTTPStatus.OK, content_type, content, cache="no-cache")
            except Exception:
                self._unexpected_error()

        def do_POST(self):
            try:
                path = urlsplit(self.path).path
                if path not in POST_ENDPOINTS:
                    self._send(HTTPStatus.NOT_FOUND, "application/json", {"error": "Endpoint not found."})
                    return

                allowed, retry_after = self.server.rate_limiter.allow(self.client_address[0])
                if not allowed:
                    self._send(
                        HTTPStatus.TOO_MANY_REQUESTS,
                        "application/json",
                        {"error": "Write request limit exceeded. Retry shortly."},
                        headers={"Retry-After": retry_after},
                    )
                    return

                content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
                if content_type != "application/json":
                    self._send(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "application/json", {"error": "Content-Type must be application/json."})
                    return
                if self.headers.get("Transfer-Encoding"):
                    self._send(HTTPStatus.BAD_REQUEST, "application/json", {"error": "Transfer-Encoding is not supported."})
                    return
                lengths = self.headers.get_all("Content-Length", [])
                if len(lengths) != 1 or not lengths[0].isascii() or not lengths[0].isdecimal():
                    self._send(HTTPStatus.BAD_REQUEST, "application/json", {"error": "A single valid Content-Length is required."})
                    return
                if len(lengths[0]) > len(str(MAX_BODY_BYTES)):
                    self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "application/json", {"error": "Request body is too large."})
                    return
                length = int(lengths[0])
                if length < 0 or length > MAX_BODY_BYTES:
                    self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "application/json", {"error": "Request body is too large."})
                    return
                raw = self.rfile.read(length)
                if len(raw) != length:
                    self._send(HTTPStatus.BAD_REQUEST, "application/json", {"error": "Request body is incomplete."})
                    return
                try:
                    payload = json.loads(raw.decode("utf-8")) if raw else {}
                except (UnicodeDecodeError, json.JSONDecodeError):
                    self._send(HTTPStatus.BAD_REQUEST, "application/json", {"error": "Request body must contain valid UTF-8 JSON."})
                    return
                status, response_type, body = dispatch(
                    "POST", path, payload, store=self.server.store
                )
                self._send(status, response_type, body)
            except (TimeoutError, OSError):
                self._send(HTTPStatus.REQUEST_TIMEOUT, "application/json", {"error": "Request timed out or connection closed."})
            except Exception:
                self._unexpected_error()

        def do_HEAD(self):
            path = urlsplit(self.path).path
            static = STATIC_FILES.get(path)
            if static is None:
                self._send(HTTPStatus.NOT_FOUND, "application/json", {"error": "Resource not found."})
                return
            filename, content_type = static
            try:
                content = (WEB_ROOT / filename).read_bytes()
            except OSError:
                self._send(HTTPStatus.INTERNAL_SERVER_ERROR, "application/json", {"error": "Static application asset is unavailable."})
                return
            self._send(HTTPStatus.OK, content_type, content, cache="no-cache", head=True)

    return DriveHandler


def create_server(
    host="127.0.0.1",
    port=8000,
    *,
    store_path=None,
    max_workers=32,
    request_timeout=10,
    post_rate_limit=120,
):
    server = BoundedThreadingHTTPServer(
        (host, port), make_handler(), max_workers=max_workers,
        request_timeout=request_timeout,
    )
    try:
        server.store = SimulationStore(store_path)
        server.rate_limiter = SlidingWindowRateLimiter(post_rate_limit)
    except Exception:
        server.server_close()
        raise
    return server


def _termination_signal(_signum, _frame):
    raise KeyboardInterrupt


def serve():
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    host = os.getenv("DRIVE_HOST", "127.0.0.1").strip()
    try:
        port = int(os.getenv("DRIVE_PORT", "8000"))
        max_workers = int(os.getenv("DRIVE_MAX_WORKERS", "32"))
        request_timeout = float(os.getenv("DRIVE_REQUEST_TIMEOUT", "10"))
        post_rate_limit = int(os.getenv("DRIVE_POST_RATE_LIMIT", "120"))
    except ValueError as exc:
        raise SystemExit("DRIVE_PORT, DRIVE_MAX_WORKERS, DRIVE_REQUEST_TIMEOUT and DRIVE_POST_RATE_LIMIT must be numeric.") from exc
    allow_remote = os.getenv("DRIVE_ALLOW_REMOTE", "0").lower() in {"1", "true", "yes"}
    if host not in {"127.0.0.1", "localhost", "::1"} and not allow_remote:
        raise SystemExit("Remote binding is disabled. Set DRIVE_ALLOW_REMOTE=1 only behind an authenticated, access-controlled environment.")
    if not 1 <= port <= 65535:
        raise SystemExit("DRIVE_PORT must be between 1 and 65535.")
    if not 1 <= max_workers <= 256:
        raise SystemExit("DRIVE_MAX_WORKERS must be between 1 and 256.")
    if request_timeout <= 0:
        raise SystemExit("DRIVE_REQUEST_TIMEOUT must be greater than zero.")
    if not 1 <= post_rate_limit <= 10000:
        raise SystemExit("DRIVE_POST_RATE_LIMIT must be between 1 and 10000.")

    server = create_server(
        host, port, max_workers=max_workers,
        request_timeout=request_timeout, post_rate_limit=post_rate_limit,
    )
    signal.signal(signal.SIGTERM, _termination_signal)
    LOGGER.info(json.dumps({
        "event": "server_started",
        "application": "DRIVE",
        "version": __version__,
        "host": host,
        "port": port,
        "max_workers": max_workers,
        "post_rate_limit_per_minute": post_rate_limit,
        "mode": "SIMULATION",
    }))
    print(f"DRIVE simulation available at http://{host}:{port}")
    print("SIMULATION ONLY: synthetic aggregate data; no live dispatch or person-level data.")
    try:
        server.serve_forever(poll_interval=0.5)
    except KeyboardInterrupt:
        LOGGER.info('{"event":"server_stopping","application":"DRIVE"}')
    finally:
        server.shutdown()
        server.server_close()
        server.store.close()
