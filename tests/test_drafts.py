from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from katctl.coffee import MockStripeTransport
from katctl.config import CoffeeConfig, KatConfig
from katctl.drafts import DraftEngine, DraftStateError
from katctl.github_client import MockGitHubTransport
from katctl.store import KatStore


class TestDraftEngine(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.data_dir = Path(self._tmp.name)
        self.store = KatStore(self.data_dir / "kat.db")
        self.github = MockGitHubTransport()
        self.stripe = MockStripeTransport()
        self.config = KatConfig(
            coffee=CoffeeConfig(
                stripe_payment_link="https://buy.stripe.com/test_demo",
                paypal_me_url="https://paypal.me/demo",
                coffee_label="Buy Me a Coffee",
            )
        )
        self.engine = DraftEngine(
            store=self.store,
            github=self.github,
            stripe=self.stripe,
            config=self.config,
            data_dir=self.data_dir,
        )

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_execute_requires_approved_status(self) -> None:
        draft = self.engine.create_polish_pr_draft("demo/bare-repo")
        self.assertEqual(draft["status"], "pending")
        with self.assertRaises(DraftStateError):
            self.engine.execute(draft["id"])

    def test_approve_and_execute_polish_pr_draft(self) -> None:
        draft = self.engine.create_polish_pr_draft("demo/bare-repo")
        approved = self.engine.approve(draft["id"])
        self.assertEqual(approved["status"], "approved")

        executed = self.engine.execute(draft["id"])
        self.assertEqual(executed["status"], "executed")
        self.assertIn("html_url", executed["result"])

        logs = self.store.list_audit_log()
        actions = [entry["action"] for entry in logs]
        self.assertIn("draft.created", actions)
        self.assertIn("draft.approved", actions)
        self.assertIn("draft.executed", actions)

    def test_reject_draft_prevents_approval_and_execution(self) -> None:
        draft = self.engine.create_metadata_draft(
            "demo/bare-repo", description="Updated description"
        )
        rejected = self.engine.reject(draft["id"], reason="Not needed")
        self.assertEqual(rejected["status"], "rejected")
        with self.assertRaises(DraftStateError):
            self.engine.execute(draft["id"])

    def test_approve_and_execute_stripe_link_draft(self) -> None:
        draft = self.engine.create_stripe_link_draft(
            name="Buy Me a Coffee", amount_cents=500, currency="usd"
        )
        self.engine.approve(draft["id"])
        executed = self.engine.execute(draft["id"])
        self.assertEqual(executed["status"], "executed")
        self.assertTrue(executed["result"]["url"].startswith("https://buy.stripe.com/"))


if __name__ == "__main__":
    unittest.main()
