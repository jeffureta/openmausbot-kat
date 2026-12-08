from __future__ import annotations

import unittest

from katctl.auditor import audit_repository, build_polish_plan
from katctl.coffee import COFFEE_END_MARKER, COFFEE_START_MARKER


class TestAuditor(unittest.TestCase):
    def test_audit_repository_full_score(self) -> None:
        repo = {
            "full_name": "jeff/kat",
            "name": "kat",
            "description": "A clean CLI tool",
            "homepage": "https://example.com",
            "topics": ["cli", "python"],
            "license": {"spdx_id": "MIT"},
        }
        files = [
            "README.md",
            "LICENSE",
            "CONTRIBUTING.md",
            "SECURITY.md",
            ".github/FUNDING.yml",
            ".github/workflows/ci.yml",
            "tests/test_main.py",
        ]
        readme = (
            "# kat\n\n## Installation\n\npip install kat\n\n"
            "## Usage\n\nkat --help\n\n"
            f"{COFFEE_START_MARKER}\n- [Stripe](https://buy.stripe.com/abc)\n{COFFEE_END_MARKER}\n"
        )
        result = audit_repository(repo, files, readme)
        self.assertEqual(result["repo"], "jeff/kat")
        self.assertEqual(result["score"], 100)
        self.assertEqual(result["grade"], "A")
        self.assertTrue(result["passed"])
        self.assertEqual(
            set(result["pillars"].keys()),
            {
                "documentation",
                "community_health",
                "metadata_hygiene",
                "engineering_signals",
                "sponsorship_coffee",
            },
        )
        self.assertEqual(result["findings"], [])

    def test_audit_repository_empty_repo_scores_low_with_findings(self) -> None:
        repo = {"full_name": "jeff/empty", "name": "empty"}
        result = audit_repository(repo, [], None)
        self.assertEqual(result["score"], 0)
        self.assertEqual(result["grade"], "F")
        self.assertFalse(result["passed"])
        self.assertGreater(len(result["findings"]), 0)

    def test_build_polish_plan_adds_missing_files_and_coffee_block(self) -> None:
        repo = {"full_name": "jeff/kat", "name": "kat", "description": ""}
        files = ["README.md"]
        readme = "# kat\n\nHello.\n"
        coffee_cfg = {
            "stripe_payment_link": "https://buy.stripe.com/abc",
            "paypal_me_url": "https://paypal.me/jeff",
            "button_label": "Buy Me a Coffee",
        }
        plan = build_polish_plan(
            repo,
            files,
            readme,
            coffee_cfg,
            include_coffee=True,
            include_metadata=True,
        )
        self.assertIn("files", plan)
        self.assertIn("metadata", plan)
        self.assertIn("summary", plan)
        self.assertIn("README.md", plan["files"])
        self.assertIn(COFFEE_START_MARKER, plan["files"]["README.md"])
        self.assertIn(".github/FUNDING.yml", plan["files"])
        self.assertIn("CONTRIBUTING.md", plan["files"])
        self.assertIn("SECURITY.md", plan["files"])
        self.assertIn("description", plan["metadata"])

    def test_build_polish_plan_is_idempotent_for_readme(self) -> None:
        repo = {"full_name": "jeff/kat", "name": "kat", "description": "CLI"}
        files = ["README.md", "CONTRIBUTING.md", "SECURITY.md", ".github/FUNDING.yml"]
        coffee_cfg = {"stripe_payment_link": "https://buy.stripe.com/abc"}
        plan1 = build_polish_plan(repo, files, "# kat\n", coffee_cfg)
        updated_readme = plan1["files"]["README.md"]
        plan2 = build_polish_plan(repo, files, updated_readme, coffee_cfg)
        self.assertNotIn("README.md", plan2["files"])


if __name__ == "__main__":
    unittest.main()
