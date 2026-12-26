# Changelog

All notable changes to DRIVE are documented here.

## [1.4.0] - 2026-12-26

### Added
- PBKDF2-SHA256 password hash generation CLI and single-administrator sign-in.
- Bounded server-side sessions with idle expiration, sign-out and server-side revocation.
- Administrator-only application APIs, one-use pre-login tokens and CSRF protection on POST requests.
- Configurable login throttling and optional HTTPS-origin enforcement.
- Caddy reverse-proxy configuration and Docker Compose TLS override with Secure session cookies.
- Authentication, session, CSRF, login-throttle and frontend sign-in contract tests.

### Security
- Docker Compose requires a configured administrator password hash; no default credential is shipped.
- The local unauthenticated development mode is limited to loopback binding.
- The TLS profile terminates HTTPS at Caddy and keeps the DRIVE upstream on the private Compose network.

## [1.3.0] - 2026-12-26

### Added
- Offline workspace backup, verification and safe restore CLI using SQLite's online backup API.
- Automatic verified pre-restore snapshots before overwriting an existing database.
- Per-client sliding-window write rate limiting, bounded HTTP request workers and socket timeouts.
- Request IDs, structured response logs, additional browser isolation headers and graceful SIGTERM shutdown.
- Container build context exclusions and bounded Docker Compose resource settings.

### Hardened
- SQLite FULL synchronous mode, secure-delete setting and trusted-schema restrictions.
- POSIX workspace database permissions restricted to owner read/write.
- Request framing rejects duplicate/malformed content lengths and incomplete request bodies.

### Tests
- Add backup/restore, tamper detection, rate limiter, HTTP 429 and POSIX file-permission regression coverage.

## [1.2.1] - 2026-12-26

### Fixed
- Keep shared in-memory SQLite state alive across the store's short-lived operation connections.
- Expose a readiness endpoint that verifies workspace database access and schema compatibility.
- Point the Docker Compose health check at readiness rather than liveness.

### Tests
- Add regression coverage for in-memory persistence, incompatible workspace schemas and readiness failure responses.

## [1.2.0] - 2026-12-24

### Added
- Local SQLite workspace for explicitly saved plan and scenario-comparison snapshots.
- Run history API with bounded pagination and immutable run-detail replay.
- SHA-256 result checksums and append-only event hash chaining with a verification endpoint.
- Dashboard run history, replay, explicit save actions and integrity status.
- Persistent Docker Compose named volume for the local simulation database.
- Tests for database reopen, concurrent writes, checksum tampering, API persistence and workspace UI contracts.

### Security and limitations
- No update/delete API is exposed for saved records.
- Integrity verification is local hash-chain consistency, not a digital signature or externally anchored audit.
- Only synthetic aggregate planning inputs/results are intended for the workspace.

## [1.1.0] - 2026-12-24

### Added
- Exact global one-to-one unit/zone assignment using bounded bitmask dynamic programming and deterministic tie-breaking.
- Five curated what-if cases: baseline, peak service window, coverage priority, travel sensitivity and reduced capacity.
- Scenario comparison API with per-case assignments, normalized weights, volume, grid-distance and coverage-gap metrics.
- Synthetic morning, afternoon, evening and overnight aggregate demand analytics with reconciled totals.
- Scenario laboratory dashboard with allocation overlays and JSON/CSV exports.
- Additional optimizer, scenario validation, API, analytics and static frontend contract tests.

### Improved
- Peak-window selected-volume reporting now reflects scenario-adjusted synthetic counts.
- POST endpoints require `application/json`; JSON responses reject non-finite numeric values.
- Dashboard and API documentation describe exact matching and scenario sensitivity boundaries.

### Safety
- Scenario modifiers are server-defined; clients cannot submit arbitrary unit availability or demand multiplier changes.
- Scenario scores remain relative sensitivity indicators, not forecasts or operational recommendations.

## [1.0.0] - 2026-12-24

### Added
- Local-first synthetic-data patrol planning simulator and responsive command dashboard.
- Explainable zone-level planner balancing aggregate demand, coverage gap, proximity and shift load.
- JSON health, overview, zone, unit, activity and planning endpoints.
- Input validation, bounded request bodies, same-origin operation and defensive HTTP security headers.
- Python unit and HTTP integration tests, C++17 smoke validation and GitHub Actions CI.
- Container deployment files with non-root execution and loopback-only host exposure.
- Architecture, API, deployment, safety, contribution and implementation documentation.

### Security and safety
- No live police data, person tracking, face recognition, individual risk scoring or autonomous dispatch.
- Loopback binding is the default; remote binding requires explicit opt-in.
