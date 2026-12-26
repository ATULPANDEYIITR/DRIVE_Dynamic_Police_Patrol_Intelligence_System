"""Persistence, concurrency and local hash-chain tests."""

from concurrent.futures import ThreadPoolExecutor
import os
import sqlite3
import stat
import tempfile
from pathlib import Path
import unittest

from drive.store import SimulationStore, StoreError, ZERO_HASH


class SimulationStoreTests(unittest.TestCase):
    def setUp(self):
        self.workspace = tempfile.TemporaryDirectory()
        self.database_path = str(Path(self.workspace.name) / "workspace.sqlite3")
        self.store = SimulationStore(self.database_path)

    def tearDown(self):
        self.workspace.cleanup()

    def save(self, title):
        return self.store.save_run(
            "plan", title, {"max_assignments": 2},
            {"mode": "SIMULATION", "summary": {"assignments_created": 2}},
        )

    def test_in_memory_store_persists_across_operation_connections(self):
        store = SimulationStore(":memory:")
        try:
            saved = store.save_run(
                "plan", "In-memory run", {"max_assignments": 2},
                {"mode": "SIMULATION", "summary": {"assignments_created": 2}},
            )
            record = store.get_run(saved["run_id"])
            self.assertEqual(record["title"], "In-memory run")
            self.assertTrue(store.verify_chain()["valid"])
            self.assertEqual(store.check_ready()["status"], "available")
        finally:
            store.close()

    def test_readiness_rejects_an_unsupported_schema_version(self):
        with sqlite3.connect(self.database_path) as connection:
            connection.execute("PRAGMA user_version = 999")
        with self.assertRaises(StoreError):
            self.store.check_ready()

    @unittest.skipUnless(os.name == "posix", "POSIX file permissions only")
    def test_workspace_database_file_is_owner_only(self):
        mode = stat.S_IMODE(Path(self.database_path).stat().st_mode)
        self.assertEqual(mode, 0o600)

    def test_round_trip_survives_store_reinitialization(self):
        saved = self.save("Round trip")
        reopened = SimulationStore(self.database_path)
        record = reopened.get_run(saved["run_id"])
        self.assertEqual(record["title"], "Round trip")
        self.assertEqual(record["result"]["summary"]["assignments_created"], 2)
        self.assertTrue(reopened.verify_chain()["valid"])

    def test_first_event_anchors_to_zero_hash(self):
        saved = self.save("First")
        self.assertEqual(saved["previous_hash"], ZERO_HASH)
        self.assertTrue(self.store.verify_chain()["valid"])

    def test_hash_chain_detects_result_tampering(self):
        first = self.save("First")
        second = self.save("Second")
        with sqlite3.connect(self.database_path) as connection:
            connection.execute(
                "UPDATE simulation_runs SET result_json = ? WHERE run_id = ?",
                ('{"mode":"CHANGED"}', first["run_id"]),
            )
        audit = self.store.verify_chain()
        self.assertFalse(audit["valid"])
        self.assertEqual(audit["status"], "invalid")
        self.assertEqual(audit["first_invalid_sequence"], 1)
        self.assertEqual(audit["checked_events"], 2)

    def test_concurrent_appends_keep_a_valid_chain(self):
        with ThreadPoolExecutor(max_workers=8) as executor:
            saved = list(executor.map(self.save, [f"Run {index}" for index in range(12)]))
        self.assertEqual(len({item["run_id"] for item in saved}), 12)
        audit = self.store.verify_chain()
        self.assertTrue(audit["valid"])
        self.assertEqual(audit["checked_events"], 12)

    def test_history_is_newest_first_and_bounded(self):
        self.save("One")
        self.save("Two")
        self.save("Three")
        history = self.store.list_runs(limit=2)
        self.assertEqual(history["total"], 3)
        self.assertEqual([item["title"] for item in history["runs"]], ["Three", "Two"])
        self.assertEqual(self.store.list_runs(limit=2, offset=2)["runs"][0]["title"], "One")

    def test_invalid_run_kind_and_title_are_rejected(self):
        with self.assertRaises(ValueError):
            self.store.save_run("dispatch", "Invalid", {}, {})
        with self.assertRaises(ValueError):
            self.store.save_run("plan", "   ", {}, {})
        with self.assertRaises(ValueError):
            self.store.save_run("plan", "x" * 81, {}, {})

    def test_database_from_newer_schema_is_rejected(self):
        newer_path = str(Path(self.workspace.name) / "newer.sqlite3")
        with sqlite3.connect(newer_path) as connection:
            connection.execute("PRAGMA user_version = 999")
        with self.assertRaises(StoreError):
            SimulationStore(newer_path)

    def test_list_limits_are_validated(self):
        for value in (0, 101, True, "20"):
            with self.subTest(value=value), self.assertRaises(ValueError):
                self.store.list_runs(limit=value)


if __name__ == "__main__":
    unittest.main()
