"""Backup, verification and restore regression tests for the DRIVE workspace."""

import sqlite3
import tempfile
from pathlib import Path
import unittest

from drive.maintenance import (
    MaintenanceError,
    backup_workspace,
    restore_workspace,
    verify_workspace,
)
from drive.store import SimulationStore


class WorkspaceMaintenanceTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.database = self.root / "drive.sqlite3"
        self.store = SimulationStore(self.database)
        self.store.save_run(
            "plan", "Baseline plan", {"max_assignments": 2},
            {"mode": "SIMULATION", "summary": {"assignments_created": 2}},
        )
        self.store.save_run(
            "comparison", "Scenario review", {"scenarios": ["baseline", "reduced_capacity"]},
            {"mode": "SIMULATION", "scenario_count": 2},
        )

    def tearDown(self):
        self.store.close()
        self.temp.cleanup()

    def test_backup_is_consistent_and_preserves_event_chain(self):
        target = self.root / "backups" / "snapshot.sqlite3"
        result = backup_workspace(self.database, target)
        self.assertEqual(result["status"], "created")
        self.assertEqual(result["verified_events"], 2)
        self.assertEqual(len(result["sha256"]), 64)
        self.assertTrue(verify_workspace(target)["valid"])

    def test_backup_refuses_to_overwrite_existing_file(self):
        target = self.root / "existing.sqlite3"
        target.write_bytes(b"do not replace")
        with self.assertRaises(MaintenanceError):
            backup_workspace(self.database, target)
        self.assertEqual(target.read_bytes(), b"do not replace")

    def test_backup_refuses_same_source_and_destination(self):
        with self.assertRaises(MaintenanceError):
            backup_workspace(self.database, self.database)

    def test_verify_detects_result_tampering(self):
        with sqlite3.connect(self.database) as connection:
            connection.execute(
                "UPDATE simulation_runs SET result_json = ? WHERE sequence = 1",
                ('{"mode":"ALTERED"}',),
            )
        with self.assertRaisesRegex(MaintenanceError, "invalid at sequence 1"):
            verify_workspace(self.database)

    def test_restore_refuses_to_replace_existing_database_by_default(self):
        backup = self.root / "snapshot.sqlite3"
        backup_workspace(self.database, backup)
        target = self.root / "target.sqlite3"
        target_store = SimulationStore(target)
        target_store.save_run(
            "plan", "Target data", {},
            {"mode": "SIMULATION", "summary": {"assignments_created": 1}},
        )
        target_store.close()
        with self.assertRaisesRegex(MaintenanceError, "already exists"):
            restore_workspace(backup, target)
        self.assertEqual(SimulationStore(target).list_runs()["total"], 1)

    def test_restore_recreates_verified_history(self):
        backup = self.root / "snapshot.sqlite3"
        backup_workspace(self.database, backup)
        target = self.root / "restored.sqlite3"
        result = restore_workspace(backup, target)
        self.assertEqual(result["status"], "restored")
        self.assertIsNone(result["pre_restore_backup"])
        restored = SimulationStore(target)
        self.assertEqual(restored.list_runs()["total"], 2)
        self.assertTrue(restored.verify_chain()["valid"])
        restored.close()

    def test_overwrite_creates_a_pre_restore_backup(self):
        backup = self.root / "snapshot.sqlite3"
        backup_workspace(self.database, backup)
        target = self.root / "target.sqlite3"
        original = SimulationStore(target)
        original.save_run(
            "plan", "Original target", {},
            {"mode": "SIMULATION", "summary": {"assignments_created": 1}},
        )
        original.close()
        result = restore_workspace(backup, target, overwrite=True)
        self.assertEqual(result["status"], "restored")
        self.assertTrue(Path(result["pre_restore_backup"]).is_file())
        previous = SimulationStore(result["pre_restore_backup"])
        self.assertEqual(previous.list_runs()["total"], 1)
        previous.close()
        restored = SimulationStore(target)
        self.assertEqual(restored.list_runs()["total"], 2)
        restored.close()

    def test_restore_rejects_corrupted_backup(self):
        backup = self.root / "broken.sqlite3"
        with sqlite3.connect(backup) as connection:
            connection.execute("CREATE TABLE unrelated (value TEXT)")
        with self.assertRaises(MaintenanceError):
            restore_workspace(backup, self.root / "new-target.sqlite3")


if __name__ == "__main__":
    unittest.main()
