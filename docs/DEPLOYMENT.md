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

The application reads process environment variables directly. `.env.example` is a reference template; the standard-library server does not automatically parse `.env` files.

## Docker Compose

```bash
docker compose -f compose.yaml up --build
```

The container listens on its private interface, while the host publishes port 8000 only on `127.0.0.1`. The image runs as an unprivileged user. Compose also sets a read-only root filesystem, drops Linux capabilities and disables privilege escalation.

## Operational limitations

This application has no login, role management, persistence, TLS termination or production observability. Do not publish the demo directly to a public network or connect it to operational systems. Any hosted adaptation requires a separate threat model, authenticated reverse proxy, access controls, TLS, audit design and privacy/legal approval.
