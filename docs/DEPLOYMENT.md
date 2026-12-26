# Deployment

## Local run

```bash
python main.py
```

Open `http://127.0.0.1:8000`. The default bind is loopback-only.

## Environment

| Variable | Default | Purpose |
|---|---|---|
| `DRIVE_HOST` | `127.0.0.1` | Bind address |
| `DRIVE_PORT` | `8000` | HTTP port, from 1 to 65535 |
| `DRIVE_ALLOW_REMOTE` | `0` | Must be explicitly enabled for non-loopback binding |
| `DRIVE_DB_PATH` | `instance/drive.sqlite3` | SQLite database path for saved simulation runs |

The application reads process environment variables directly. The default database parent directory is created automatically. Only explicitly saved synthetic runs and their parameters are persisted. `.env.example` is a reference template; the standard-library server does not automatically parse `.env` files.

## Health and readiness

- `GET /api/health` is a liveness check. It confirms the HTTP process is responding.
- `GET /api/ready` is a readiness check. It verifies that the configured SQLite workspace is queryable and uses the supported schema version.
- Docker Compose uses `/api/ready` for its container health check, so an unavailable or incompatible workspace is reported as unhealthy rather than being hidden by a successful liveness response.

## Docker Compose

```bash
docker compose -f compose.yaml up --build
```

The container listens on its private interface, while the host publishes port 8000 only on `127.0.0.1`. The image runs as an unprivileged user. Compose mounts a named `drive-data` volume at `/data` and sets `DRIVE_DB_PATH=/data/drive.sqlite3`; this preserves saved simulation runs across container replacement. The application filesystem remains read-only, Linux capabilities are dropped and privilege escalation is disabled.

## Operational limitations

This application has no login, role management, multi-user isolation, TLS termination or production observability. The local SQLite workspace is for a single trusted local operator. Do not publish the demo directly to a public network or connect it to operational systems. Any hosted adaptation requires a separate threat model, authenticated reverse proxy, access controls, TLS, audit design and privacy/legal approval.
