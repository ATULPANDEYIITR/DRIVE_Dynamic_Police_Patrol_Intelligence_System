# Security policy

## Scope

DRIVE is a demonstration simulator that uses fictional, aggregate zone-level data. It is not an operational law-enforcement, dispatch or surveillance product.

## Reporting a vulnerability

Please report security issues through GitHub's private vulnerability reporting feature or a private Security Advisory in this repository. Do not publish credentials, personal data or exploit details in a public issue.

## Security controls

- Python standard-library runtime with no third-party application dependencies.
- Loopback-only server binding by default.
- Explicit opt-in required for remote binding.
- Same-origin API, no permissive CORS policy, 16 KiB request-body limit, strict route allowlist and content-length framing validation.
- Configurable per-client POST rate limits, bounded request worker pool and socket timeouts.
- Random request IDs and structured response logs that exclude query strings, request bodies, cookies and client IP addresses.
- SQLite FULL synchronous mode, schema checks, local event-chain verification and owner-only database file permissions on POSIX systems.
- Online SQLite backups, verified restore and automatic pre-restore snapshots when replacing an existing database.
- Content Security Policy, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` and restrictive `Permissions-Policy` headers.
- Non-root container user, read-only root filesystem, dropped Linux capabilities and no-new-privileges setting.
- Environment files and local runtime artifacts excluded from version control.

## Deployment warning

The included demo has no built-in authentication or authorization. Rate limiting and worker caps do not replace access control. Keep it on loopback or behind a separately managed VPN/authenticated access gateway with TLS at the boundary. Do not expose it directly to the public internet, connect it to live systems, or use it to make operational decisions. A real-world adaptation would require a separate security architecture, legal authority review, privacy and human-rights impact assessment, independent validation and a human accountability process.
