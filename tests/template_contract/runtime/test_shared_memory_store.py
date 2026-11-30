#!/usr/bin/env python3
"""Contract tests for the shared memory store.

Every case runs on a throwaway Git repository and its own database, never on
the real store. The store must keep every body and revision, keep reuse
eligibility apart from retention, and fail a write without changing what is
already stored.
"""

from __future__ import annotations

import importlib.util
import sqlite3
import subprocess
import sys
import tempfile
import unittest
import warnings
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[3]
_SPEC = importlib.util.spec_from_file_location(
    "memory_store", ROOT / "scripts/harness/memory-store.py"
)
assert _SPEC is not None and _SPEC.loader is not None
ms = importlib.util.module_from_spec(_SPEC)
sys.modules[_SPEC.name] = ms
_SPEC.loader.exec_module(ms)

SHORT = {"task_ref": "SPEC-0001-TSK-0001", "context": "why the retry was dropped"}


def git(cwd: Path, *args: str) -> None:
    subprocess.run(
        ["git", "-C", str(cwd), *args],
        check=True,
        capture_output=True,
        env={
            "GIT_AUTHOR_NAME": "t",
            "GIT_AUTHOR_EMAIL": "t@example.invalid",
            "GIT_COMMITTER_NAME": "t",
            "GIT_COMMITTER_EMAIL": "t@example.invalid",
            "HOME": str(cwd),
            "PATH": "/usr/bin:/bin",
        },
    )


class SharedMemoryStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        # Python 3.14 turns the store's binding warnings into errors.
        self.enterContext(warnings.catch_warnings())
        warnings.simplefilter("error", DeprecationWarning)
        self._temp = tempfile.TemporaryDirectory()
        self.root = Path(self._temp.name) / "main"
        self.root.mkdir()
        git(self.root, "init", "-q", "-b", "main")
        (self.root / "source.md").write_text("v1\n", encoding="utf-8")
        git(self.root, "add", "source.md")
        git(self.root, "commit", "-q", "-m", "init")
        ms.init_store(self.root, "ws-test")

    def tearDown(self) -> None:
        self._temp.cleanup()

    def put(self, revision: int = 0, **overrides: object) -> dict:
        fields: dict = {
            "memory_id": "m1",
            "tier": "short-term",
            "owner": "Platform Engineer",
            "body": SHORT,
            "sources": ["source.md"],
            "expected_revision": revision,
        }
        fields.update(overrides)
        return ms.put(self.root, **fields)

    def revisions(self) -> int:
        with sqlite3.connect(ms.store_path(self.root)) as db:
            return db.execute("SELECT count(*) FROM revision").fetchone()[0]

    def test_linked_worktree_reaches_the_same_store(self) -> None:
        self.put(eligibility="current")
        linked = Path(self._temp.name) / "linked"
        git(self.root, "worktree", "add", "-q", str(linked))
        self.assertEqual(ms.store_path(self.root), ms.store_path(linked))
        got = ms.read(linked, memory_id="m1")
        self.assertEqual("ws-test", got["workspace_id"])
        self.assertEqual(SHORT, got["memories"][0]["body"])
        self.assertFalse((linked / ".workspace-memory").exists())

    def test_revision_keeps_every_body_and_eligibility_is_not_retention(
        self,
    ) -> None:
        self.put(eligibility="current")
        self.put(1, body={**SHORT, "context": "second"}, eligibility="current")
        self.put(2, eligibility="withdrawn")
        self.assertEqual([], ms.read(self.root, memory_id="m1")["memories"])
        history = ms.read(self.root, memory_id="m1", history=True)
        self.assertTrue(history["history"])
        self.assertEqual([1, 2, 3], [m["revision"] for m in history["memories"]])
        self.assertEqual("second", history["memories"][1]["body"]["context"])

    def test_source_change_drops_default_read_and_keeps_history(self) -> None:
        self.put(eligibility="current")
        (self.root / "source.md").write_text("v2\n", encoding="utf-8")
        got = ms.read(self.root, memory_id="m1")
        self.assertEqual([], got["memories"])
        self.assertEqual("source-changed", got["excluded"][0]["reason"])
        self.assertEqual(1, len(ms.read(self.root, history=True)["memories"]))

    def test_history_reports_each_revision_source_status(self) -> None:
        self.put(eligibility="current")

        def status() -> list[str]:
            history = ms.read(self.root, history=True)["memories"]
            return [m["source_status"] for m in history]

        self.assertEqual(["current"], status())
        (self.root / "source.md").write_text("v2\n", encoding="utf-8")
        self.assertEqual(["changed"], status())
        (self.root / "source.md").unlink()
        self.assertEqual(["unavailable"], status())

    def test_stale_revision_stores_a_conflict_without_overwriting(self) -> None:
        self.put(eligibility="current")
        self.put(1, body={**SHORT, "context": "winner"}, eligibility="current")
        with self.assertRaises(ms.StoreError) as raised:
            self.put(1, body={**SHORT, "context": "late"})
        self.assertEqual("MEMORY_CONFLICT", raised.exception.code)
        self.assertTrue(raised.exception.data["stored"])
        self.assertEqual(2, raised.exception.data["current_revision"])
        current = ms.read(self.root, memory_id="m1")["memories"][0]
        self.assertEqual("winner", current["body"]["context"])
        conflicts = ms.read(self.root, memory_id="m1", history=True)["conflicts"]
        self.assertEqual("current", conflicts[0]["source_status"])
        self.assertEqual("late", conflicts[0]["body"]["context"])

    def test_over_quota_rejects_only_the_new_write(self) -> None:
        self.put(eligibility="current")
        before = self.revisions()
        with mock.patch.dict(ms.TIER_QUOTA, {"short-term": 1}):
            with self.assertRaises(ms.StoreError) as raised:
                self.put(1, body={**SHORT, "context": "more"})
            self.assertEqual("MEMORY_CAPACITY_EXCEEDED", raised.exception.code)
            with self.assertRaises(ms.StoreError) as conflict:
                self.put(0, body={**SHORT, "context": "late"})
            self.assertEqual("MEMORY_CONFLICT", conflict.exception.code)
            self.assertFalse(conflict.exception.data["stored"])
        self.assertEqual(before, self.revisions())
        self.assertEqual(SHORT, ms.read(self.root)["memories"][0]["body"])

    def test_payload_limit_tier_change_and_status_copy_are_rejected(self) -> None:
        cases = {
            "MEMORY_PAYLOAD_TOO_LARGE": {"body": {**SHORT, "context": "x" * 300_000}},
            "MEMORY_SCHEMA": {"body": {**SHORT, "status": "completed"}},
        }
        for code, override in cases.items():
            with self.subTest(code=code), self.assertRaises(ms.StoreError) as raised:
                self.put(**override)
            self.assertEqual(code, raised.exception.code)
        self.put()
        with self.assertRaises(ms.StoreError) as raised:
            self.put(
                1,
                tier="long-term",
                body={"claim": "c", "reason": "r"},
            )
        self.assertEqual("MEMORY_SCHEMA", raised.exception.code)

    def test_idempotent_retry_writes_once(self) -> None:
        first = self.put(idempotency_key="k1")
        again = self.put(idempotency_key="k1")
        self.assertEqual(first["revision"], again["revision"])
        self.assertEqual(1, self.revisions())

    def test_retried_conflict_is_stored_and_charged_once(self) -> None:
        self.put()
        self.put(1)
        for _ in range(2):
            with self.assertRaises(ms.StoreError) as raised:
                self.put(1, body={**SHORT, "context": "late"}, idempotency_key="k2")
            self.assertEqual("MEMORY_CONFLICT", raised.exception.code)
        history = ms.read(self.root, history=True)
        self.assertEqual(1, len(history["conflicts"]))

    def test_corrupt_store_is_unavailable(self) -> None:
        ms.store_path(self.root).write_bytes(b"not a database" * 100)
        with self.assertRaises(ms.StoreError) as raised:
            ms.read(self.root)
        self.assertEqual("MEMORY_UNAVAILABLE", raised.exception.code)

    def test_store_uses_rollback_journal_not_wal(self) -> None:
        self.put()
        with sqlite3.connect(ms.store_path(self.root)) as db:
            self.assertEqual("delete", db.execute("PRAGMA journal_mode").fetchone()[0])
        wal = ms.store_path(self.root).with_name("memory.sqlite3-wal")
        self.assertFalse(wal.exists())

    def test_backup_replaces_atomically_and_failure_keeps_previous(self) -> None:
        self.put(eligibility="current")
        ms.backup(self.root)
        backup = ms.store_path(self.root).with_name("memory.backup.sqlite3")
        previous = backup.read_bytes()
        self.put(1, body={**SHORT, "context": "after backup"})
        failing = mock.patch.object(
            ms, "_verify_backup", side_effect=sqlite3.DatabaseError("x")
        )
        with failing, self.assertRaises(ms.StoreError) as raised:
            ms.backup(self.root)
        self.assertEqual("MEMORY_BACKUP_FAILED", raised.exception.code)
        self.assertEqual(previous, backup.read_bytes())
        self.assertFalse(backup.with_name("memory.backup.sqlite3.tmp").exists())
        ms.backup(self.root)
        with sqlite3.connect(backup) as db:
            count = db.execute("SELECT count(*) FROM revision").fetchone()[0]
        self.assertEqual(2, count)

    def test_unreachable_store_creates_no_second_database(self) -> None:
        other = Path(self._temp.name) / "other"
        other.mkdir()
        git(other, "init", "-q")
        with self.assertRaises(ms.StoreError) as raised:
            ms.read(other)
        self.assertEqual("MEMORY_UNAVAILABLE", raised.exception.code)
        self.assertFalse((other / ".workspace-memory").exists())

    def test_usage_reports_logical_and_observed_physical_bytes(self) -> None:
        self.put()
        report = ms.usage(self.root)
        self.assertGreater(report["logical"]["short-term"], 0)
        self.assertFalse(report["physical_limit_enforced"])
        self.assertLessEqual(report["runtime_files"], ms.MAX_RUNTIME_FILES)


if __name__ == "__main__":
    unittest.main()
