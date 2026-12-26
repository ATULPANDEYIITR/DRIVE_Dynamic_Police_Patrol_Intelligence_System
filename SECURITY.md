# Security policy

## Scope

DRIVE is a demonstration simulator that uses fictional, aggregate zone-level data. It is not an operational law-enforcement, dispatch or surveillance product.

## Reporting a vulnerability

Please report security issues through GitHub's private vulnerability reporting feature or a private Security Advisory in this repository. Do not publish credentials, personal data or exploit details in a public issue.

## Security controls

- Python standard-library runtime with no third-party application dependencies.
- Loopback-only server binding by default.
- Explicit opt-in required for remote binding.
- Single configured administrator with PBKDF2-SHA256 password hash; no default credential.
- Bounded server-side sessions, idle expiry, session revocation and SHA-256 token-digest storage.
- HttpOnly, SameSite=Strict session cookies; Secure cookies in the TLS profile.
- One-use pre-login tokens, CSRF request headers and optional exact HTTPS Origin validation.
- Protected application APIs, generic credential errors and per-client login throttling.
- Docker Compose requires a configured administrator password hash.
- Same-origin API, no permissive CORS policy, 16 KiB request-body limit, strict route allowlist and content-length framing validation.
- Configurable per-client POST rate limits, bounded request worker pool and socket timeouts.
- Random request IDs and structured response logs that exclude query strings, request bodies, cookies and client IP addresses.
- SQLite FULL synchronous mode, schema checks, local event-chain verification and owner-only database file permissions on POSIX systems.
- Online SQLite backups, verified restore and automatic pre-restore snapshots when replacing an existing database.
- Content Security Policy, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` and restrictive `Permissions-Policy` headers.
- Non-root container user, read-only root filesystem, dropped Linux capabilities and no-new-privileges setting.
- Environment files and local runtime artifacts excluded from version control.

## Deployment warning

The local Python development mode remains unauthenticated only when bound to loopback and no administrator hash is configured. Docker Compose requires a password hash and protects application APIs with the administrator session. The optional Caddy profile terminates HTTPS, sets Secure session cookies and configures same-origin checks. This is single-administrator access control, not multi-user RBAC or enterprise SSO. Rate limiting and worker caps do not replace TLS or access control. Do not expose the direct HTTP server publicly, connect it to live systems, or use it to make operational decisions. A real-world adaptation would require a separate security architecture, legal authority review, privacy and human-rights impact assessment, independent validation and a human accountability process.
