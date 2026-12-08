from __future__ import annotations

import os
import stat
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from katctl.config import (
    DEFAULT_DATA_DIR,
    CoffeeConfig,
    KatConfig,
    load_config,
    mask_secret,
    resolve_github_token,
    resolve_stripe_api_key,
    save_config,
)


class TestConfig(unittest.TestCase):
    def test_defaults(self) -> None:
        self.assertEqual(DEFAULT_DATA_DIR, Path("data"))
        cfg = KatConfig()
        self.assertEqual(cfg.owner, "")
        self.assertEqual(cfg.transport, "auto")
        self.assertFalse(cfg.include_private)
        self.assertEqual(cfg.ignore_repos, [])
        self.assertEqual(cfg.allowlist_repos, [])
        self.assertEqual(cfg.coffee.coffee_label, "Buy Me a Coffee")
        self.assertEqual(cfg.coffee.stripe_api_key_env, "STRIPE_API_KEY")

    def test_load_missing_returns_default(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            cfg = load_config(Path(tmp))
            self.assertEqual(cfg, KatConfig())

    def test_save_and_load_roundtrip_and_permissions(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "katdata"
            cfg = KatConfig(
                owner="octocat",
                transport="live",
                github_token="ghp_secret123456",
                include_private=True,
                ignore_repos=["foo/bar"],
                coffee=CoffeeConfig(
                    stripe_payment_link="https://buy.stripe.com/test",
                    coffee_label="Tip me",
                ),
            )
            saved_path = save_config(data_dir, cfg)
            self.assertTrue(saved_path.exists())
            mode = stat.S_IMODE(os.stat(saved_path).st_mode)
            self.assertEqual(mode, 0o600)

            loaded = load_config(data_dir)
            self.assertEqual(loaded, cfg)

    def test_resolve_github_token_precedence(self) -> None:
        cfg = KatConfig(github_token="cfg_tok")
        with patch.dict(os.environ, {"GITHUB_TOKEN": "env_tok"}, clear=False):
            tok, src = resolve_github_token(cfg)
            self.assertEqual(tok, "env_tok")
            self.assertEqual(src, "env")

        with patch.dict(os.environ, {}, clear=True):
            with patch("katctl.config.subprocess.run") as mock_run:
                mock_run.return_value.returncode = 0
                mock_run.return_value.stdout = "gh_cli_tok\n"
                tok, src = resolve_github_token(cfg)
                self.assertEqual(tok, "gh_cli_tok")
                self.assertEqual(src, "gh-cli")

            with patch("katctl.config.subprocess.run", side_effect=FileNotFoundError):
                tok, src = resolve_github_token(cfg)
                self.assertEqual(tok, "cfg_tok")
                self.assertEqual(src, "config")

            empty_cfg = KatConfig()
            with patch("katctl.config.subprocess.run", side_effect=FileNotFoundError):
                tok, src = resolve_github_token(empty_cfg)
                self.assertIsNone(tok)
                self.assertEqual(src, "none")

    def test_resolve_stripe_api_key(self) -> None:
        cfg = CoffeeConfig(stripe_api_key="sk_cfg", stripe_api_key_env="MY_STRIPE_KEY")
        kat_cfg = KatConfig(coffee=cfg)
        with patch.dict(os.environ, {"MY_STRIPE_KEY": "sk_env"}, clear=False):
            self.assertEqual(resolve_stripe_api_key(kat_cfg), "sk_env")
        with patch.dict(os.environ, {}, clear=True):
            self.assertEqual(resolve_stripe_api_key(kat_cfg), "sk_cfg")
        with patch.dict(os.environ, {}, clear=True):
            self.assertIsNone(resolve_stripe_api_key(KatConfig()))

    def test_mask_secret(self) -> None:
        self.assertEqual(mask_secret(""), "")
        self.assertEqual(mask_secret("abcd"), "****")
        self.assertEqual(mask_secret("ghp_1234567890"), "ghp_...7890")


if __name__ == "__main__":
    unittest.main()
