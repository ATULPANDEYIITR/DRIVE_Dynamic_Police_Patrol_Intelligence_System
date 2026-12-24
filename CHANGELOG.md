# Changelog

All notable changes to DRIVE are documented here.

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
