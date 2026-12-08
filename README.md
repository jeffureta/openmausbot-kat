# openmausbot-kat (`katctl`)

[![CI](https://github.com/your-org/openmausbot-kat/actions/workflows/ci.yml/badge.svg)](https://github.com/your-org/openmausbot-kat/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](LICENSE)
[![Python 3.11+](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)

**Kat** is an autonomous GitHub portfolio auditor, polish drafter, and Buy Me a Coffee funding-link manager built for **OpenMausBot**.

## Overview

`katctl` inspects GitHub repositories, scores their documentation and community-health readiness (`AuditScore`), generates safe draft improvements (`PolishDraft`), and configures GitHub `FUNDING.yml` manifests (`FundingManifest`) with Stripe and PayPal links (`CoffeeConfig`).

Key principles:
- **Zero-Cost Local Execution**: Runs with Python 3.11+ standard library; no paid APIs or external runtime dependencies required.
- **Offline Mock Mode**: Test and preview every command against realistic mock repositories without a GitHub token.
- **Strict Draft-First Guardrails**: All mutating operations default to dry-run/draft mode. Live GitHub writes require explicit `--apply` confirmation.

## Quickstart (Offline Mock Mode)

### Installation

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### Usage

Run `katctl` in offline mock mode to audit and preview polish drafts without touching GitHub:

```bash
# Audit all mock repositories
python3 -m katctl --mock audit

# Generate polish drafts for a specific repository (dry-run)
python3 -m katctl --mock polish your-org/example-repo

# Preview a Buy Me a Coffee FUNDING.yml manifest
python3 -m katctl --mock coffee preview
```

## Live GitHub Setup

1. Export a GitHub Personal Access Token with `repo` scope:
   ```bash
   export GITHUB_TOKEN="ghp_your_token_here"
   ```
2. Run a read-only audit against your GitHub account or organization:
   ```bash
   python3 -m katctl audit --owner your-github-handle
   ```
3. To apply a `PolishDraft` or `FundingManifest` to a live repository, pass `--apply` explicitly:
   ```bash
   python3 -m katctl polish your-github-handle/your-repo --apply
   ```

## Buy Me a Coffee (Stripe & PayPal) Setup

`katctl` manages `CoffeeConfig` using clean, config-driven placeholders—never hardcode real secrets or personal URLs in the repository.

Configure your funding links via environment variables or local config (`data/coffee_config.json`, gitignored):

```json
{
  "stripe_payment_link": "https://buy.stripe.com/test_placeholder",
  "paypal_me_url": "https://paypal.me/your-handle",
  "custom_label": "Buy Me a Coffee"
}
```

Preview or apply `.github/FUNDING.yml`:

```bash
python3 -m katctl coffee preview
python3 -m katctl coffee apply your-github-handle/your-repo --apply
```

## Strict Draft-First Guardrails

`DraftGuardrail` enforces that:
1. Every `polish` and `coffee apply` command defaults to **draft/dry-run** mode.
2. Live GitHub mutations are blocked unless `--apply` is explicitly provided.
3. Every action is recorded as an `AuditEntry` in the local audit log (`data/audit.log`).

## OpenMausBot Wiring

Sanitized templates for integrating Kat into OpenMausBot are provided in `docs/openmausbot/`:
- `docs/openmausbot/SOUL.template.md` — Kat's persona, tone, and guardrail rules.
- `docs/openmausbot/SKILL.template.md` — CLI skill definition for OpenMausBot.
- `docs/openmausbot/routines.template.json` — Scheduled audit and digest routines.

## Running Tests

```bash
python3 -m unittest discover -s tests -v
```

<!-- kat:coffee:start -->
## Support

If you find `openmausbot-kat` useful, consider supporting its development via `.github/FUNDING.yml` (configured with your own Stripe Payment Link or PayPal.Me URL).
<!-- kat:coffee:end -->
