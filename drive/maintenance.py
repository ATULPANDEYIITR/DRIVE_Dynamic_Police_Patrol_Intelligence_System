"""Offline backup, verification and restore tools for the local DRIVE workspace.

Restore operations should only be performed while the DRIVE application is stopped.
"""

from __future__ import annotations

from contextlib import closing
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys
from uuid import uuid4

from .store import SCHEMA_VERSION, SimulationStore, StoreError, ZERO_HASH, _sha256, default_database_path


class MaintenanceError(RuntimeError):
    """Raised when a workspace maintenance operation cannot be completed."""


def _database_file(value: str | os.PathLike[str]) -> Path:
    if str(value) == ":memory:":
        raise MaintenanceError("File-based workspace maintenance does not support :memory: databases.")
    return Path(value).expanduser().resolve()


def _readonly_connection(path: Path) -> sqlite3.Connection:
    if not path.is_file():
        raise MaintenanceError(f"Database file does not exist: {path}")
    connection = sqlite3.connect(path.as_uri() + "?mode=ro", uri=True, timeout=10.0)
    connection.row_factory = sqlite3.Row
    return connection


def verify_workspace(database_path: str | os.PathLike[str]) -> dict:
    """Check SQLite integrity, schema compatibility and the complete event chain."""
    path = _database_file(database_path)
    try:
        with closing(_readonly_connection(path)) as connection:
            integrity = connection.execute("PRAGMA integrity_check").fetchone()[0]
            if integrity != "ok":
                raise MaintenanceError(f"SQLite integrity check failed: {integrity}")
            schema_version = connection.execute("PRAGMA user_version").fetchone()[0]
            if schema_version != SCHEMA_VERSION:
                raise MaintenanceError(
                    f"Unsupported schema version {schema_version}; expected {SCHEMA_VERSION}."
                )
            columns = {
                row["name"] for row in connection.execute("PRAGMA table_info(simulation_runs)")
            }
            required = {
                "sequence", "run_id", "run_type", "title", "created_at",
                "parameters_json", "result_json", "result_sha256",
                "previous_hash", "event_hash",
            }
            if not required.issubset(columns):
                raise MaintenanceError("Workspace is missing required simulation_runs columns.")
            rows = connection.execute(
                "SELECT * FROM simulation_runs ORDER BY sequence ASC"
            ).fetchall()

        expected_previous = ZERO_HASH
        chain_head = ZERO_HASH
        for row in rows:
            actual_result_hash = _sha256(row["result_json"])
            actual_event_hash = SimulationStore._event_hash(
                row["run_id"], row["run_type"], row["title"], row["created_at"],
                row["parameters_json"], row["result_sha256"], row["previous_hash"],
            )
            valid = (
                row["previous_hash"] == expected_previous
                and row["result_sha256"] == actual_result_hash
                and row["event_hash"] == actual_event_hash
            )
            if not valid:
                raise MaintenanceError(
                    f"Workspace audit chain is invalid at sequence {row['sequence']}."
                )
            expected_previous = row["event_hash"]
            chain_head = row["event_hash"]

        return {
            "valid": True,
            "integrity_check": "ok",
            "schema_version": schema_version,
            "verified_events": len(rows),
            "chain_head": chain_head,
        }
    except MaintenanceError:
        raise
    except (OSError, sqlite3.Error, ValueError) as exc:
        raise MaintenanceError("Workspace verification failed.") from exc


def _file_sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _sqlite_backup(source: Path, destination: Path) -> None:
    try:
        with closing(sqlite3.connect(source, timeout=30.0)) as source_db:
            with closing(sqlite3.connect(destination, timeout=30.0)) as destination_db:
                source_db.backup(destination_db, pages=256, sleep=0.05)
    except (OSError, sqlite3.Error) as exc:
        raise MaintenanceError("SQLite backup operation failed.") from exc


def _restrict_file_permissions(path: Path) -> None:
    if os.name == "posix":
        path.chmod(0o600)


def backup_workspace(
    database_path: str | os.PathLike[str] | None,
    destination: str | os.PathLike[str],
) -> dict:
    """Create and verify a consistent SQLite backup without stopping the app."""
    source = _database_file(database_path or default_database_path())
    target = Path(destination).expanduser().resolve()
    if source == target:
        raise MaintenanceError("Backup destination must differ from the active database.")
    if not source.is_file():
        raise MaintenanceError(f"Database file does not exist: {source}")
    if target.exists():
        raise MaintenanceError(f"Backup destination already exists: {target}")

    target.parent.mkdir(parents=True, exist_ok=True)
    temporary = target.with_name(f".{target.name}.{uuid4().hex}.tmp")
    try:
        _sqlite_backup(source, temporary)
        verification = verify_workspace(temporary)
        _restrict_file_permissions(temporary)
        os.replace(temporary, target)
        return {
            "status": "created",
            "backup_path": str(target),
            "sha256": _file_sha256(target),
            **verification,
        }
    except Exception:
        temporary.unlink(missing_ok=True)
        raise


def restore_workspace(
    backup_path: str | os.PathLike[str],
    database_path: str | os.PathLike[str] | None,
    *,
    overwrite: bool = False,
) -> dict:
    """Restore a verified backup; preserve a pre-restore backup when overwriting."""
    source = _database_file(backup_path)
    target = _database_file(database_path or default_database_path())
    if source == target:
        raise MaintenanceError("Backup source and target database must differ.")
    verification = verify_workspace(source)
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists() and not overwrite:
        raise MaintenanceError(
            "Target database already exists. Use --overwrite to replace it safely."
        )
    if Path(str(target) + "-wal").exists() or Path(str(target) + "-shm").exists():
        raise MaintenanceError(
            "SQLite sidecar files exist. Stop DRIVE and close all database connections before restoring."
        )

    previous_backup = None
    if target.exists():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        previous_backup = target.with_name(f"{target.name}.pre-restore-{stamp}.sqlite3")
        if previous_backup.exists():
            previous_backup = target.with_name(
                f"{target.name}.pre-restore-{stamp}-{uuid4().hex[:8]}.sqlite3"
            )
        backup_workspace(target, previous_backup)

    temporary = target.with_name(f".{target.name}.{uuid4().hex}.restore")
    try:
        _sqlite_backup(source, temporary)
        restored_verification = verify_workspace(temporary)
        _restrict_file_permissions(temporary)
        os.replace(temporary, target)
    except Exception:
        temporary.unlink(missing_ok=True)
        raise

    return {
        "status": "restored",
        "database_path": str(target),
        "pre_restore_backup": str(previous_backup) if previous_backup else None,
        **restored_verification,
        "source_backup_verified_events": verification["verified_events"],
    }


def _default_backup_path() -> Path:
    timestamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return Path("backups") / f"drive-{timestamp}.sqlite3"


def main(argv: list[str] | None = None) -> int:
    import argparse

    parser = argparse.ArgumentParser(
        prog="python -m drive.maintenance",
        description="Verify, back up and restore the local DRIVE SQLite workspace.",
    )
    parser.add_argument("--database", default=default_database_path(), help="Workspace SQLite file.")
    commands = parser.add_subparsers(dest="command", required=True)
    backup_parser = commands.add_parser("backup", help="Create a consistent workspace backup.")
    backup_parser.add_argument("--output", type=Path, default=_default_backup_path())
    verify_parser = commands.add_parser("verify", help="Verify a database or backup.")
    verify_parser.add_argument("path", type=Path, nargs="?", help="File to verify; defaults to --database.")
    restore_parser = commands.add_parser("restore", help="Restore a verified backup (stop DRIVE first).")
    restore_parser.add_argument("backup", type=Path)
    restore_parser.add_argument("--overwrite", action="store_true", help="Replace an existing database after backing it up.")

    args = parser.parse_args(argv)
    try:
        if args.command == "backup":
            result = backup_workspace(args.database, args.output)
        elif args.command == "verify":
            result = verify_workspace(args.path or args.database)
        else:
            result = restore_workspace(args.backup, args.database, overwrite=args.overwrite)
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    except MaintenanceError as exc:
        print(json.dumps({"status": "error", "error": str(exc)}), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
