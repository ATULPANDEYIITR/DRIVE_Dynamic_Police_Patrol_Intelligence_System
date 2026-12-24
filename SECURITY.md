# Security policy

## Scope

DRIVE is a demonstration simulator that uses fictional, aggregate zone-level data. It is not an operational law-enforcement, dispatch or surveillance product.

## Reporting a vulnerability

Please report security issues through GitHub's private vulnerability reporting feature or a private Security Advisory in this repository. Do not publish credentials, personal data or exploit details in a public issue.

## Security controls

- Python standard-library runtime with no third-party application dependencies.
- Loopback-only server binding by default.
- Explicit opt-in required for remote binding.
- Same-origin API, no permissive CORS policy, request-body size limit and strict route allowlist.
- Content Security Policy, `X-Content-Type-Options`, `X-Frame-Options`, `Referrer-Policy` and restrictive `Permissions-Policy` headers.
- Non-root container user, read-only root filesystem, dropped Linux capabilities and no-new-privileges setting.
- Environment files and local runtime artifacts excluded from version control.

## Deployment warning

The included demo has no authentication or authorization. Do not expose it to the public internet, connect it to live systems, or use it to make operational decisions. A real deployment would require a separate security architecture, authentication, authorization, audit controls, privacy impact assessment, legal review and independent validation.
