# DRIVE implementation plan

## Product boundary

Deliver a local-first, synthetic-data patrol planning simulator that demonstrates transparent allocation of available units across fictional service zones. The product is advisory and educational. It must not ingest live police feeds, identify or track people, generate individual risk scores, or make autonomous enforcement or dispatch decisions.

## Definition of done

- [x] Preserve the original repository state on a dedicated backup branch before changing `main`.
- [x] Keep the project within the DRIVE patrol-planning simulation purpose.
- [x] Provide a documented Python application and a responsive browser dashboard.
- [x] Include fictional, zone-aggregated demo data and deterministic, explainable assignment logic.
- [x] Validate request types, numeric ranges, weight totals and assignment limits.
- [x] Enforce same-origin API access, bounded request bodies and defensive HTTP security headers.
- [x] Keep the default server binding on loopback and require explicit opt-in for remote binding.
- [x] Add unit and HTTP integration tests, plus a C++17 build smoke test.
- [x] Add CI for supported Python versions, JavaScript syntax and C++ build/test.
- [x] Add container configuration with non-root execution and loopback-only host publishing.
- [x] Document setup, configuration, architecture, API, safety boundaries and deployment.
- [ ] Verify a clean clone, build, test run and CI workflow after the GitHub update.
- [ ] Publish a release tag (tag creation is not exposed by the connected GitHub interface).

## Prioritized milestones

1. **Core engine and API:** synthetic data model, validation, explainable planner, local HTTP server and integration tests.
2. **User experience:** responsive operations dashboard, coverage visualization, unit readiness, simulation controls and accessible status feedback.
3. **Delivery quality:** CI, C++ smoke test, container hardening, documentation and configuration examples.
4. **Verification:** run the full test matrix, inspect the final commit diff, confirm branch head and workflow status, and record any environment limitations.

## Key decisions

- Use the Python standard library to keep the application dependency-free and reproducible.
- Use fictional zone identifiers and synthetic counts rather than real addresses, coordinates, identities or live incident data.
- Keep all planning outputs advisory, expose scoring components, and require human review.
- Keep remote binding disabled by default. The Compose example binds the host port to `127.0.0.1`.
- Preserve the existing C++/CMake entry point as a lightweight C++17 core validation target.
