from __future__ import annotations

import sqlite3
import tempfile
import unittest
from pathlib import Path

from katctl.store import KatStore


class TestKatStore(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.db_path = Path(self._tmp.name) / "kat.db"
        self.store = KatStore(self.db_path)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_wal_mode_enabled(self) -> None:
        with sqlite3.connect(self.db_path) as conn:
            mode = conn.execute("PRAGMA journal_mode;").fetchone()[0]
            self.assertEqual(mode.lower(), "wal")

    def test_repository_crud(self) -> None:
        self.store.upsert_repository(
            full_name="demo/bare-repo",
            owner="demo",
            name="bare-repo",
            score=40,
            metadata={"stars": 2},
        )
        repo = self.store.get_repository("demo/bare-repo")
        self.assertIsNotNone(repo)
        assert repo is not None
        self.assertEqual(repo["score"], 40)
        self.assertEqual(repo["metadata"]["stars"], 2)

        self.store.upsert_repository(
            full_name="demo/bare-repo",
            owner="demo",
            name="bare-repo",
            score=85,
            metadata={"stars": 3},
        )
        repos = self.store.list_repositories()
        self.assertEqual(len(repos), 1)
        self.assertEqual(repos[0]["score"], 85)

    def test_drafts_lifecycle(self) -> None:
        draft_id = self.store.create_draft(
            repo_full_name="demo/bare-repo",
            kind="readme",
            title="Add README",
            body="# bare-repo",
            status="pending",
        )
        draft = self.store.get_draft(draft_id)
        self.assertIsNotNone(draft)
        assert draft is not None
        self.assertEqual(draft["status"], "pending")
        self.assertEqual(draft["title"], "Add README")

        self.store.update_draft_status(draft_id, "approved", pr_url="https://github.com/demo/bare-repo/pull/1")
        updated = self.store.get_draft(draft_id)
        assert updated is not None
        self.assertEqual(updated["status"], "approved")
        self.assertEqual(updated["pr_url"], "https://github.com/demo/bare-repo/pull/1")

        pending = self.store.list_drafts(status="pending")
        self.assertEqual(pending, [])
        approved = self.store.list_drafts(status="approved")
        self.assertEqual(len(approved), 1)

    def test_audit_log_and_tips(self) -> None:
        self.store.append_audit("scan", "demo/bare-repo", {"score": 40})
        logs = self.store.list_audit_log(limit=10)
        self.assertEqual(len(logs), 1)
        self.assertEqual(logs[0]["action"], "scan")
        self.assertEqual(logs[0]["details"]["score"], 40)

        self.store.upsert_tip(
            tip_id="tip_1",
            source="stripe",
            amount_cents=500,
            currency="usd",
            repo_full_name="demo/bare-repo",
            status="succeeded",
        )
        tips = self.store.list_tips()
        self.assertEqual(len(tips), 1)
        self.assertEqual(tips[0]["amount_cents"], 500)


if __name__ == "__main__":
    unittest.main()
