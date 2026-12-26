"""Local SQLite persistence and tamper-evident event chaining for synthetic runs."""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from uuid import uuid4


SCHEMA_VERSION = 1
ZERO_HASH = "0" * 64


class StoreError(RuntimeError):
    """Raised when the local simulation workspace cannot be accessed."""


def _canonical(value):
    return json.dumps(
        value, sort_keys=True, separators=(",", ":"), ensure_ascii=False, allow_nan=False
    )


def _sha256(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def default_database_path():
    return os.environ.get("DRIVE_DB_PATH", "instance/drive.sqlite3")


class SimulationStore:
    """Append-only SQLite workspace for synthetic plan and comparison snapshots.

    The hash chain is a local integrity aid. It is not a digital signature,
    external timestamp, access-control boundary or protection against an actor
    who can rewrite the entire database.
    """

    def __init__(self, path=None):
        self.path = str(path or default_database_path())
        self._memory_uri = None
        self._memory_anchor = None
        if self.path == ":memory:":
            self._memory_uri = f"file:drive-{uuid4().hex}?mode=memory&cache=shared"
            self._memory_anchor = sqlite3.connect(
                self._memory_uri, uri=True, timeout=5.0, isolation_level=None
            )
        else:
            target = Path(self.path).expanduser()
            target.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
            self.path = str(target)
        self._initialize()
        if self._memory_uri is None and os.name == "posix":
            try:
                Path(self.path).chmod(0o600)
            except OSError as exc:
                raise StoreError("Workspace file permissions could not be restricted.") from exc

    def _connect(self):
        connection = sqlite3.connect(
            self._memory_uri or self.path,
            uri=self._memory_uri is not None,
            timeout=5.0,
            isolation_level=None,
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA busy_timeout = 5000")
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA synchronous = FULL")
        connection.execute("PRAGMA secure_delete = ON")
        connection.execute("PRAGMA trusted_schema = OFF")
        return connection

    def _initialize(self):
        try:
            with closing(self._connect()) as connection:
                connection.execute("PRAGMA journal_mode = WAL")
                current_version = connection.execute("PRAGMA user_version").fetchone()[0]
                if current_version > SCHEMA_VERSION:
                    raise StoreError(
                        f"Database schema {current_version} is newer than supported schema {SCHEMA_VERSION}."
                    )
                connection.execute(
                    """
                    CREATE TABLE IF NOT EXISTS simulation_runs (
                        sequence INTEGER PRIMARY KEY AUTOINCREMENT,
                        run_id TEXT NOT NULL UNIQUE,
                        run_type TEXT NOT NULL CHECK (run_type IN ('plan', 'comparison')),
                        title TEXT NOT NULL,
                        created_at TEXT NOT NULL,
                        parameters_json TEXT NOT NULL,
                        result_json TEXT NOT NULL,
                        result_sha256 TEXT NOT NULL,
                        previous_hash TEXT NOT NULL,
                        event_hash TEXT NOT NULL
                    )
                    """
                )
                connection.execute(
                    "CREATE INDEX IF NOT EXISTS idx_simulation_runs_created "
                    "ON simulation_runs(sequence DESC)"
                )
                connection.execute(f"PRAGMA user_version = {SCHEMA_VERSION}")
        except (sqlite3.Error, OSError) as exc:
            raise StoreError("Local simulation workspace could not be initialized.") from exc

    def check_ready(self):
        """Verify that the workspace database and supported schema are usable."""
        try:
            with closing(self._connect()) as connection:
                version = connection.execute("PRAGMA user_version").fetchone()[0]
                table = connection.execute(
                    "SELECT 1 FROM sqlite_master WHERE type = 'table' "
                    "AND name = 'simulation_runs'"
                ).fetchone()
                if version != SCHEMA_VERSION or table is None:
                    raise StoreError("Local simulation workspace schema is not ready.")
                connection.execute("SELECT 1 FROM simulation_runs LIMIT 1").fetchone()
        except (sqlite3.Error, OSError) as exc:
            raise StoreError("Local simulation workspace is not ready.") from exc
        return {"status": "available", "schema_version": SCHEMA_VERSION}

    def close(self):
        """Release the anchor connection used by an in-memory workspace."""
        if self._memory_anchor is not None:
            self._memory_anchor.close()
            self._memory_anchor = None

    @staticmethod
    def validate_title(title):
        if not isinstance(title, str):
            raise ValueError("title must be a string.")
        cleaned = " ".join(title.split())
        if not 1 <= len(cleaned) <= 80:
            raise ValueError("title must contain between 1 and 80 characters.")
        if any(ord(char) < 32 for char in cleaned):
            raise ValueError("title contains unsupported control characters.")
        return cleaned

    @staticmethod
    def _event_hash(
        run_id, run_type, title, created_at, parameters_json,
        result_sha256, previous_hash,
    ):
        material = {
            "run_id": run_id,
            "run_type": run_type,
            "title": title,
            "created_at": created_at,
            "parameters_json": parameters_json,
            "result_sha256": result_sha256,
            "previous_hash": previous_hash,
            "schema_version": SCHEMA_VERSION,
        }
        return _sha256(_canonical(material))

    def save_run(self, run_type, title, parameters, result):
        if not isinstance(run_type, str) or run_type not in {"plan", "comparison"}:
            raise ValueError("run_type must be 'plan' or 'comparison'.")
        title = self.validate_title(title)
        parameters_json = _canonical(parameters)
        result_json = _canonical(result)
        result_hash = _sha256(result_json)
        run_id = str(uuid4())
        created_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

        try:
            with closing(self._connect()) as connection:
                connection.execute("BEGIN IMMEDIATE")
                previous = connection.execute(
                    "SELECT event_hash FROM simulation_runs ORDER BY sequence DESC LIMIT 1"
                ).fetchone()
                previous_hash = previous["event_hash"] if previous else ZERO_HASH
                event_hash = self._event_hash(
                    run_id, run_type, title, created_at, parameters_json,
                    result_hash, previous_hash,
                )
                connection.execute(
                    """
                    INSERT INTO simulation_runs (
                        run_id, run_type, title, created_at, parameters_json,
                        result_json, result_sha256, previous_hash, event_hash
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    (
                        run_id, run_type, title, created_at, parameters_json,
                        result_json, result_hash, previous_hash, event_hash,
                    ),
                )
                sequence = connection.execute("SELECT last_insert_rowid()").fetchone()[0]
                connection.execute("COMMIT")
        except (sqlite3.Error, OSError) as exc:
            raise StoreError("Simulation run could not be saved.") from exc

        return {
            "sequence": sequence,
            "run_id": run_id,
            "run_type": run_type,
            "title": title,
            "created_at": created_at,
            "result_sha256": result_hash,
            "previous_hash": previous_hash,
            "event_hash": event_hash,
            "advisory_only": True,
            "mode": "SIMULATION",
        }

    @staticmethod
    def _row_to_record(row, *, include_result=True):
        record = {
            "sequence": row["sequence"],
            "run_id": row["run_id"],
            "run_type": row["run_type"],
            "title": row["title"],
            "created_at": row["created_at"],
            "result_sha256": row["result_sha256"],
            "previous_hash": row["previous_hash"],
            "event_hash": row["event_hash"],
            "mode": "SIMULATION",
            "advisory_only": True,
        }
        if include_result:
            record["parameters"] = json.loads(row["parameters_json"])
            record["result"] = json.loads(row["result_json"])
        else:
            parameters = json.loads(row["parameters_json"])
            result = json.loads(row["result_json"])
            record["parameters"] = parameters
            record["summary"] = (
                result.get("summary", {})
                if row["run_type"] == "plan"
                else {
                    "scenario_count": result.get("scenario_count", 0),
                    "comparison_id": result.get("comparison_id"),
                }
            )
        return record

    def list_runs(self, limit=20, offset=0):
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 100:
            raise ValueError("limit must be an integer from 1 to 100.")
        if isinstance(offset, bool) or not isinstance(offset, int) or not 0 <= offset <= 100_000:
            raise ValueError("offset must be an integer from 0 to 100000.")
        try:
            with closing(self._connect()) as connection:
                rows = connection.execute(
                    "SELECT * FROM simulation_runs ORDER BY sequence DESC LIMIT ? OFFSET ?",
                    (limit, offset),
                ).fetchall()
                total = connection.execute(
                    "SELECT COUNT(*) FROM simulation_runs"
                ).fetchone()[0]
            return {
                "runs": [self._row_to_record(row, include_result=False) for row in rows],
                "total": total,
                "limit": limit,
                "offset": offset,
                "mode": "SIMULATION",
            }
        except (sqlite3.Error, OSError, json.JSONDecodeError) as exc:
            raise StoreError("Simulation history could not be read.") from exc

    def get_run(self, run_id):
        try:
            with closing(self._connect()) as connection:
                row = connection.execute(
                    "SELECT * FROM simulation_runs WHERE run_id = ?", (run_id,)
                ).fetchone()
            if row is None:
                return None
            return self._row_to_record(row)
        except (sqlite3.Error, OSError, json.JSONDecodeError) as exc:
            raise StoreError("Saved simulation run could not be read.") from exc

    def verify_chain(self):
        checked = 0
        expected_previous = ZERO_HASH
        first_invalid = None
        chain_head = ZERO_HASH
        try:
            with closing(self._connect()) as connection:
                rows = connection.execute(
                    "SELECT * FROM simulation_runs ORDER BY sequence ASC"
                ).fetchall()
            for row in rows:
                checked += 1
                actual_result_hash = _sha256(row["result_json"])
                actual_event_hash = self._event_hash(
                    row["run_id"], row["run_type"], row["title"], row["created_at"],
                    row["parameters_json"], row["result_sha256"], row["previous_hash"],
                )
                valid = (
                    row["previous_hash"] == expected_previous
                    and row["result_sha256"] == actual_result_hash
                    and row["event_hash"] == actual_event_hash
                )
                if not valid and first_invalid is None:
                    first_invalid = row["sequence"]
                expected_previous = row["event_hash"]
                chain_head = row["event_hash"]
            return {
                "status": "valid" if first_invalid is None else "invalid",
                "valid": first_invalid is None,
                "checked_events": checked,
                "first_invalid_sequence": first_invalid,
                "chain_head": chain_head,
                "verification_scope": "Local hash-chain consistency; not a signed or externally anchored audit.",
                "mode": "SIMULATION",
            }
        except (sqlite3.Error, OSError) as exc:
            raise StoreError("Audit chain could not be verified.") from exc
