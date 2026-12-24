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
- [x] Verify final `main` head and backup branch; final GitHub Actions run passed all five jobs.
- [ ] Perform a separate manual clean clone from this execution environment (blocked: outbound DNS could not resolve `github.com`; final CI did check out the actual commit and run the matrix).
- [ ] Publish a release tag (tag creation is not exposed by the connected GitHub interface).

## Advanced milestone: scenario analysis and optimization

- [x] Replace greedy local selection with exact global one-to-one assignment over the bounded synthetic dataset.
- [x] Add a server-controlled five-scenario what-if catalog and comparison API.
- [x] Add synthetic time-band analytics with cross-checks against the daily sample total.
- [x] Add scenario result cards, allocation overlays and JSON/CSV exports.
- [x] Test global optimality on an example where greedy selection is suboptimal.
- [x] Add frontend contract tests for dashboard IDs, same-origin assets, API wiring and responsive/reduced-motion styles.
- [x] Test scenario validation, capacity constraints, adjusted metrics and API behavior.
- [ ] Verify final upgrade CI on the current `main` head.

## Persistent workspace and audit milestone

- [x] Add versioned local SQLite schema and explicit workspace path configuration.
- [x] Persist plan and comparison snapshots only after a deliberate save action.
- [x] Add bounded run-history listing and immutable detail retrieval for replay.
- [x] Add result checksums and a linked SHA-256 event chain with verification API.
- [x] Add dashboard save, browse, replay and integrity-check controls.
- [x] Add concurrency, restart, tamper-detection, schema-version, explicit-save-only and API failure-path tests.
- [x] Configure Docker Compose named-volume persistence with a read-only container root filesystem.
- [ ] Verify the current upgrade's full CI matrix.

## Prioritized milestones

1. **Core engine and API:** synthetic data model, validation, explainable planner, local HTTP server and integration tests. Completed.
2. **User experience:** responsive operations dashboard, coverage visualization, unit readiness, simulation controls and accessible status feedback. Completed.
3. **Delivery quality:** CI, C++ smoke test, container hardening, documentation and configuration examples. Completed.
4. **Verification:** previous release passed all five CI jobs; manual clean clone and tag operations remain environment/tooling limitations.
5. **Advanced simulation:** exact assignment optimization, scenario analysis and temporal demand analytics. Implemented; final upgrade CI pending.

## Key decisions

- Use the Python standard library to keep the application dependency-free and reproducible.
- Use fictional zone identifiers and synthetic counts rather than real addresses, coordinates, identities or live incident data.
- Keep all planning outputs advisory, expose scoring components, and require human review.
- Keep remote binding disabled by default. The Compose example binds the host port to `127.0.0.1`.
- Preserve the existing C++/CMake entry point as a lightweight C++17 core validation target.
- Avoid external hosting or resources: no existing deployment target or hosting credentials were configured, and no new costs/resources were authorized.
