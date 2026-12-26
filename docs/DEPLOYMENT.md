# Deployment

## Supported deployment profile

The supported profile is a single trusted local operator, either running the Python application on loopback or using the included Docker Compose deployment. The container publishes the application only on host loopback (127.0.0.1). This is a hardened local demonstration, not a public multi-user service.

## Local run

```bash
python main.py
```

Open http://127.0.0.1:8000. The default bind is loopback-only. Stop with Ctrl+C; the process also handles Docker's SIGTERM stop signal.

## Environment

| Variable | Default | Purpose |
|---|---|---|
| DRIVE_HOST | 127.0.0.1 | Bind address |
| DRIVE_PORT | 8000 | TCP port |
| DRIVE_ALLOW_REMOTE | 0 | Explicit opt-in required for non-loopback binding |
| DRIVE_DB_PATH | instance/drive.sqlite3 | SQLite workspace file (Docker uses /data/drive/drive.sqlite3) |
| DRIVE_MAX_WORKERS | 32 | Maximum concurrent request workers (1–256) |
| DRIVE_REQUEST_TIMEOUT | 10 | Socket timeout in seconds |
| DRIVE_POST_RATE_LIMIT | 120 | Write requests per observed client IP per 60 seconds (1–10000) |
| DRIVE_ADMIN_USERNAME | admin | Single administrator username |
| DRIVE_ADMIN_PASSWORD_HASH | unset | PBKDF2-SHA256 hash; required for Docker and non-loopback binding |
| DRIVE_COOKIE_SECURE | 0 | Set to 1 when HTTPS terminates at a reverse proxy |
| DRIVE_PUBLIC_ORIGIN | unset | Exact HTTPS origin accepted for browser POST requests |
| DRIVE_LOGIN_RATE_LIMIT | 5 | Sign-in attempts per client per 15 minutes |
| DRIVE_SESSION_TTL | 1800 | Session idle timeout in seconds |

The application reads process environment variables directly. It does not load .env files automatically. Docker Compose reads .env for interpolation and passes selected values into the container. .env.example is a reference template, not a secret store.

Generate the administrator password hash interactively with python -m drive.auth hash-password. Store only the generated value in DRIVE_ADMIN_PASSWORD_HASH; do not store the plaintext password. The sign-in uses PBKDF2-SHA256, an HttpOnly SameSite=Strict session cookie, server-side idle expiry, one-use pre-login tokens and CSRF validation. Sessions are held in memory and are revoked on server restart. There is one configured administrator account, not multi-user RBAC or enterprise SSO.

The server limits request bodies to 16 KiB, rejects ambiguous or incomplete content-length framing, applies a per-client sliding-window limit to POST routes, and caps concurrent request workers. The in-memory limiter does not coordinate across multiple processes or replicas. When a reverse proxy is involved, all requests may appear to originate from the proxy IP; DRIVE intentionally does not trust forwarded client-IP headers.

## Health and readiness

- GET /api/health is a liveness check. It confirms the HTTP process is responding.
- GET /api/ready checks that the configured SQLite workspace is queryable and uses the supported schema version.
- Dockerfile and Docker Compose health checks use /api/ready.

## Docker Compose

```bash
docker compose -f compose.yaml config --quiet
docker compose -f compose.yaml up --build -d
docker compose -f compose.yaml ps
```

Open http://127.0.0.1:8000. The host port is published only on loopback. The image runs as an unprivileged user with a read-only root filesystem, a bounded PID count, memory/CPU limits, dropped Linux capabilities, no-new-privileges and a named data volume at /data. The container receives a 30-second stop grace period so the SIGTERM handler can finish cleanly. On shutdown, DRIVE stops accepting new requests and waits for active request workers to finish; request socket timeouts bound clients that stop sending data.

To stop:

```bash
docker compose -f compose.yaml down
```

The named volume remains unless it is explicitly removed with docker compose down --volumes. Do not use the latter unless deleting the local workspace is intended.

## HTTPS with Caddy

Use the HTTPS profile for remote browser access. Caddy terminates TLS and proxies to DRIVE over the private Compose network. The profile sets DRIVE_COOKIE_SECURE=1 and DRIVE_PUBLIC_ORIGIN=https://your-domain. The application sets Secure session cookies and requires the exact public Origin on POST requests.

Prerequisites: a real DNS A/AAAA record for DRIVE_DOMAIN pointing to the Docker host, and inbound TCP ports 80/443 available. Set DRIVE_DOMAIN in .env, keep DRIVE_ADMIN_PASSWORD_HASH populated, then run:

```bash
docker compose -f compose.yaml -f compose.tls.yaml config --quiet
docker compose -f compose.yaml -f compose.tls.yaml up --build -d
docker compose -f compose.yaml -f compose.tls.yaml ps
```

Caddy obtains and renews certificates and persists them in the caddy-data volume. Its Caddyfile applies HSTS and browser security headers before proxying to drive:8000. External browser access should use the HTTPS domain, not the HTTP port. The DRIVE host port remains loopback-only. Verify DNS, firewall access and certificate issuance in the target environment before external use. Inspect the proxy with docker compose -f compose.yaml -f compose.tls.yaml logs --tail=100 caddy.

## Backup and restore

A consistent backup can be taken while the application is running:

```bash
python -m drive.maintenance --database instance/drive.sqlite3 backup --output backups/drive-2026-12-26.sqlite3
python -m drive.maintenance verify backups/drive-2026-12-26.sqlite3
```

The backup command uses SQLite's online backup API, validates the copied database, checks the append-only SHA-256 event chain and reports the backup file SHA-256. Keep an additional copy on protected storage outside the machine or Docker volume.

Restore requires a stopped application:

```bash
python -m drive.maintenance --database instance/drive.sqlite3 restore backups/drive-2026-12-26.sqlite3 --overwrite
```

An existing target is not replaced without --overwrite. When replacing one, the tool creates and reports a verified pre-restore backup first. The restore refuses to proceed when SQLite WAL/SHM sidecar files remain, which usually indicates that the application or another database connection is still open.

For Docker, create the backup inside the persistent volume:

```bash
docker compose exec drive python -m drive.maintenance backup --output /data/drive/backups/drive-backup.sqlite3
docker compose exec drive python -m drive.maintenance verify /data/drive/backups/drive-backup.sqlite3
```

To restore a Docker volume, stop the service and run the one-off maintenance command with the same volume mounted:

```bash
docker compose stop drive
docker compose run --rm drive python -m drive.maintenance restore /data/drive/backups/drive-backup.sqlite3 --overwrite
docker compose up -d drive
```

The /data/drive/backups directory is inside the application-owned subdirectory of the named volume. Copy backups off-host using your approved Docker-volume backup procedure. A backup stored only on the same volume is not disaster recovery.

## Logs and diagnostics

HTTP responses include an X-Request-ID. Structured response log records include request ID, method, URL path (without query string), status and duration. Request bodies, cookies, query strings and client IP addresses are not written by the HTTP response logger. Configure the container runtime or service manager to collect stdout/stderr and apply an appropriate retention policy.

Check:

```bash
curl -fsS http://127.0.0.1:8000/api/health
curl -fsS http://127.0.0.1:8000/api/ready
python -m drive.maintenance verify instance/drive.sqlite3
```

## Deployment security boundary

Authentication protects one configured administrator account. It does not provide multi-user isolation, enterprise identity federation or granular viewer/operator roles. Rate limiting is not a replacement for authorization. Do not expose the direct HTTP server publicly, skip the TLS reverse proxy for remote access, connect live police, emergency, CCTV or person-location feeds, or use outputs to authorize operational deployment or enforcement action. Any real-world adaptation requires independent legal, privacy, human-rights, security and operational validation.