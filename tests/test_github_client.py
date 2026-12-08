from __future__ import annotations

import os
import unittest
from unittest.mock import patch

from katctl.config import KatConfig
from katctl.github_client import (
    GitHubError,
    LiveGitHubTransport,
    MockGitHubTransport,
    build_github_transport,
)


class TestGitHubClient(unittest.TestCase):
    def test_mock_transport_seeded_repos(self) -> None:
        mock = MockGitHubTransport()
        repos = mock.list_repos("demo")
        names = [r["full_name"] for r in repos]
        self.assertIn("demo/bare-repo", names)
        self.assertIn("demo/polished-repo", names)

        bare = mock.get_repo("demo/bare-repo")
        self.assertEqual(bare["description"], "")
        tree = mock.get_repo_tree("demo/bare-repo")
        self.assertIn("main.py", tree)

        readme = mock.get_file_content("demo/polished-repo", "README.md")
        self.assertIsNotNone(readme)
        assert readme is not None
        self.assertIn("polished-repo", readme)
        self.assertIsNone(mock.get_file_content("demo/bare-repo", "README.md"))

    def test_mock_transport_mutations(self) -> None:
        mock = MockGitHubTransport()
        updated = mock.update_repo_metadata(
            "demo/bare-repo",
            description="A polished demo repo",
            topics=["python", "cli"],
        )
        self.assertEqual(updated["description"], "A polished demo repo")
        self.assertEqual(updated["topics"], ["python", "cli"])

        pr = mock.create_polish_pr(
            "demo/bare-repo",
            branch="kat/polish-readme",
            title="Add README",
            body="Adds README",
            files={"README.md": "# bare-repo\n"},
        )
        self.assertIn("html_url", pr)
        self.assertEqual(mock.get_file_content("demo/bare-repo", "README.md"), "# bare-repo\n")

        with self.assertRaises(GitHubError):
            mock.get_repo("demo/does-not-exist")

    def test_build_github_transport_selection(self) -> None:
        cfg = KatConfig(owner="demo", transport="mock")
        transport, mode = build_github_transport(cfg)
        self.assertIsInstance(transport, MockGitHubTransport)
        self.assertEqual(mode, "mock")

        with patch("katctl.github_client.resolve_github_token", return_value=("tok_123", "env")):
            auto_cfg = KatConfig(owner="demo", transport="auto")
            transport, mode = build_github_transport(auto_cfg)
            self.assertIsInstance(transport, LiveGitHubTransport)
            self.assertEqual(mode, "live")

        with patch("katctl.github_client.resolve_github_token", return_value=(None, "none")):
            auto_cfg = KatConfig(owner="demo", transport="auto")
            transport, mode = build_github_transport(auto_cfg)
            self.assertIsInstance(transport, MockGitHubTransport)
            self.assertEqual(mode, "mock")

            live_cfg = KatConfig(owner="demo", transport="live")
            with self.assertRaises(GitHubError):
                build_github_transport(live_cfg)

        # Override wins over config
        transport, mode = build_github_transport(
            KatConfig(owner="demo", transport="live"),
            transport_override="mock",
        )
        self.assertIsInstance(transport, MockGitHubTransport)
        self.assertEqual(mode, "mock")


if __name__ == "__main__":
    unittest.main()
