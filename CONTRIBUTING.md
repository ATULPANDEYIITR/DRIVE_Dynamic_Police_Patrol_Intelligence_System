# Contributing

## Development setup

- Python 3.11 or newer.
- CMake 3.20 or newer and a C++17 compiler for the optional C++ validation target.
- Node.js 22 or newer for frontend syntax validation.
- No third-party Python packages are required.

## Quality checks

```bash
python -m compileall -q drive main.py tests
python -m unittest discover -v
# Persistence tests use temporary SQLite files; the app default is instance/drive.sqlite3.
node --check web/app.js
cmake -S . -B build -DCMAKE_BUILD_TYPE=Release
cmake --build build --parallel
ctest --test-dir build --output-on-failure
```

## Change boundaries

- Keep all default data fictional and aggregate.
- Do not add person-level scoring, identity recognition, location tracking or autonomous enforcement/dispatch.
- Keep planner factors and limitations visible and testable.
- Preserve loopback-first network behavior and add tests for new API input.
- Use Conventional Commit messages, for example `feat(planner): add coverage weighting`.
