"""Small standard-library HTTP server for the DRIVE local simulation UI."""

from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import re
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


def dispatch(method, path, payload=None, *, store=None, query=""):
    """Return ``(status_code, content_type, body)`` for an API request."""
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
        server_version = "DRIVE/1.2"
        sys_version = ""

        def log_message(self, _format, *_args):
            return

        def _send(self, status, content_type, body, *, cache="no-store"):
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
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
            self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
            self.end_headers()
            self.wfile.write(encoded)

        def do_GET(self):
            parsed = urlsplit(self.path)
            path = parsed.path
            if path.startswith("/api/"):
                status, content_type, body = dispatch("GET", path, store=self.server.store, query=parsed.query)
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

        def do_POST(self):
            path = urlsplit(self.path).path
            if path not in POST_ENDPOINTS:
                self._send(HTTPStatus.NOT_FOUND, "application/json", {"error": "Endpoint not found."})
                return
            content_type = self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower()
            if content_type != "application/json":
                self._send(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, "application/json", {"error": "Content-Type must be application/json."})
                return
            if self.headers.get("Transfer-Encoding"):
                self._send(HTTPStatus.BAD_REQUEST, "application/json", {"error": "Transfer-Encoding is not supported."})
                return
            raw_length = self.headers.get("Content-Length", "")
            try:
                length = int(raw_length)
            except (TypeError, ValueError):
                self._send(HTTPStatus.BAD_REQUEST, "application/json", {"error": "A valid Content-Length is required."})
                return
            if length < 0 or length > MAX_BODY_BYTES:
                self._send(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "application/json", {"error": "Request body is too large."})
                return
            raw = self.rfile.read(length)
            try:
                payload = json.loads(raw.decode("utf-8")) if raw else {}
            except (UnicodeDecodeError, json.JSONDecodeError):
                self._send(HTTPStatus.BAD_REQUEST, "application/json", {"error": "Request body must contain valid UTF-8 JSON."})
                return
            status, response_type, body = dispatch("POST", path, payload, store=self.server.store)
            self._send(status, response_type, body)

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
            self.send_response(HTTPStatus.OK)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(content)))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.end_headers()

    return DriveHandler


def create_server(host="127.0.0.1", port=8000, *, store_path=None):
    server = ThreadingHTTPServer((host, port), make_handler())
    try:
        server.store = SimulationStore(store_path)
    except Exception:
        server.server_close()
        raise
    return server


def serve():
    host = os.getenv("DRIVE_HOST", "127.0.0.1").strip()
    try:
        port = int(os.getenv("DRIVE_PORT", "8000"))
    except ValueError as exc:
        raise SystemExit("DRIVE_PORT must be an integer.") from exc
    allow_remote = os.getenv("DRIVE_ALLOW_REMOTE", "0").lower() in {"1", "true", "yes"}
    if host not in {"127.0.0.1", "localhost", "::1"} and not allow_remote:
        raise SystemExit("Remote binding is disabled. Set DRIVE_ALLOW_REMOTE=1 only behind an authenticated, access-controlled environment.")
    if not 1 <= port <= 65535:
        raise SystemExit("DRIVE_PORT must be between 1 and 65535.")
    server = create_server(host, port)
    print(f"DRIVE simulation available at http://{host}:{port}")
    print("SIMULATION ONLY: synthetic aggregate data; no live dispatch or person-level data.")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nStopping DRIVE server...")
    finally:
        server.server_close()
