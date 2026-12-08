from __future__ import annotations

import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path

from katctl.cli import main


class TestCLI(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = self._tmp.name

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _run(self, *args: str) -> tuple[int, dict | list | str]:
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            code = main(["--data-dir", self.data_dir, "--transport", "mock", "--json", *args])
        out = buf.getvalue().strip()
        try:
            parsed = json.loads(out) if out else {}
        except json.JSONDecodeError:
            parsed = out
        return code, parsed

    def test_repos_sync_and_audit_run(self) -> None:
        code, sync_out = self._run("repos", "sync")
        self.assertEqual(code, 0)
        self.assertGreater(sync_out["synced"], 0)

        code, audit_out = self._run("audit", "run")
        self.assertEqual(code, 0)
        self.assertIn("results", audit_out)
        self.assertGreater(len(audit_out["results"]), 0)

    def test_coffee_configure_render_and_draft_stripe_link(self) -> None:
        code, cfg_out = self._run(
            "coffee",
            "configure",
            "--stripe-url",
            "https://buy.stripe.com/test_demo",
            "--paypal-url",
            "https://paypal.me/demo",
        )
        self.assertEqual(code, 0)
        self.assertEqual(
            cfg_out["coffee"]["stripe_payment_link"],
            "https://buy.stripe.com/test_demo",
        )

        code, render_out = self._run("coffee", "render")
        self.assertEqual(code, 0)
        self.assertIn("funding_yml", render_out)
        self.assertIn("readme_block", render_out)

        code, link_draft = self._run(
            "coffee", "draft-stripe-link", "--name", "Buy Me a Coffee", "--amount", "500"
        )
        self.assertEqual(code, 0)
        self.assertEqual(link_draft["status"], "pending")

    def test_polish_draft_approve_execute_and_briefing(self) -> None:
        self._run(
            "coffee",
            "configure",
            "--stripe-url",
            "https://buy.stripe.com/test_demo",
        )
        code, draft = self._run(
            "polish", "draft", "--repo", "demo/bare-repo", "--include-coffee"
        )
        self.assertEqual(code, 0)
        draft_id = str(draft["id"])

        code, listed = self._run("drafts", "list")
        self.assertEqual(code, 0)
        self.assertGreaterEqual(len(listed["drafts"]), 1)

        code, approved = self._run("drafts", "approve", draft_id)
        self.assertEqual(code, 0)
        self.assertEqual(approved["status"], "approved")

        code, executed = self._run("drafts", "execute", draft_id)
        self.assertEqual(code, 0)
        self.assertEqual(executed["status"], "executed")

        code, log_out = self._run("audit-log")
        self.assertEqual(code, 0)
        self.assertGreaterEqual(len(log_out["entries"]), 1)

        code, brief = self._run("briefing", "weekly")
        self.assertEqual(code, 0)
        self.assertIn("repos_count", brief)


if __name__ == "__main__":
    unittest.main()
