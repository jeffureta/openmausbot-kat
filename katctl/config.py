from __future__ import annotations

import json
import os
import subprocess
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

DEFAULT_DATA_DIR = Path("data")
CONFIG_FILENAME = "config.json"


@dataclass
class CoffeeConfig:
    """Configuration for coffee / tipping links and Stripe integration."""

    stripe_payment_link: str = ""
    paypal_me_url: str = ""
    coffee_label: str = "Buy Me a Coffee"
    stripe_api_key: str = ""
    stripe_api_key_env: str = "STRIPE_API_KEY"


@dataclass
class KatConfig:
    """Top-level configuration for katctl."""

    owner: str = ""
    transport: str = "auto"
    github_token: str = ""
    include_private: bool = False
    include_forks: bool = False
    include_archived: bool = False
    ignore_repos: list[str] = field(default_factory=list)
    allowlist_repos: list[str] = field(default_factory=list)
    coffee: CoffeeConfig = field(default_factory=CoffeeConfig)


def _config_path(data_dir: Path) -> Path:
    return data_dir / CONFIG_FILENAME


def load_config(data_dir: Path) -> KatConfig:
    """Load KatConfig from data_dir/config.json, returning defaults if absent."""
    path = _config_path(data_dir)
    if not path.exists():
        return KatConfig()
    raw: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    coffee_raw = raw.get("coffee") or {}
    coffee = CoffeeConfig(
        stripe_payment_link=str(coffee_raw.get("stripe_payment_link", "")),
        paypal_me_url=str(coffee_raw.get("paypal_me_url", "")),
        coffee_label=str(coffee_raw.get("coffee_label", "Buy Me a Coffee")),
        stripe_api_key=str(coffee_raw.get("stripe_api_key", "")),
        stripe_api_key_env=str(coffee_raw.get("stripe_api_key_env", "STRIPE_API_KEY")),
    )
    return KatConfig(
        owner=str(raw.get("owner", "")),
        transport=str(raw.get("transport", "auto")),
        github_token=str(raw.get("github_token", "")),
        include_private=bool(raw.get("include_private", False)),
        include_forks=bool(raw.get("include_forks", False)),
        include_archived=bool(raw.get("include_archived", False)),
        ignore_repos=list(raw.get("ignore_repos") or []),
        allowlist_repos=list(raw.get("allowlist_repos") or []),
        coffee=coffee,
    )


def save_config(data_dir: Path, config: KatConfig) -> Path:
    """Persist KatConfig to data_dir/config.json with 0o600 permissions."""
    data_dir.mkdir(parents=True, exist_ok=True)
    path = _config_path(data_dir)
    payload = json.dumps(asdict(config), indent=2) + "\n"
    path.write_text(payload, encoding="utf-8")
    os.chmod(path, 0o600)
    return path


def resolve_github_token(config: KatConfig) -> tuple[str | None, str]:
    """Resolve GitHub token from GITHUB_TOKEN env, `gh auth token`, or config."""
    env_tok = os.environ.get("GITHUB_TOKEN", "").strip()
    if env_tok:
        return env_tok, "env"

    try:
        proc = subprocess.run(
            ["gh", "auth", "token"],
            capture_output=True,
            text=True,
            timeout=5,
            check=False,
        )
        if proc.returncode == 0 and proc.stdout.strip():
            return proc.stdout.strip(), "gh-cli"
    except (FileNotFoundError, subprocess.SubprocessError, OSError):
        pass

    cfg_tok = config.github_token.strip()
    if cfg_tok:
        return cfg_tok, "config"

    return None, "none"


def resolve_stripe_api_key(config: KatConfig) -> str | None:
    """Resolve Stripe API key from configured env var or config.coffee.stripe_api_key."""
    env_name = config.coffee.stripe_api_key_env.strip() or "STRIPE_API_KEY"
    env_val = os.environ.get(env_name, "").strip()
    if env_val:
        return env_val
    cfg_val = config.coffee.stripe_api_key.strip()
    return cfg_val or None


def mask_secret(value: str) -> str:
    """Mask a secret string for safe display."""
    if not value:
        return ""
    if len(value) <= 8:
        return "*" * len(value)
    return f"{value[:4]}...{value[-4:]}"
