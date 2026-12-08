# Ubiquitous Language

This document defines the canonical domain vocabulary for `openmausbot-kat` (`katctl`). All code, tests, CLI flags, and documentation must use these terms consistently.

## Core Entities & Value Objects

### `Repository`
A GitHub repository targeted for auditing or polishing, identified by `owner/name` and carrying metadata such as description, license, README presence, topics, and visibility.

### `AuditScore`
A deterministic readiness score (0–100) computed for a `Repository` based on documentation completeness, license presence, community-health files (`CONTRIBUTING.md`, `SECURITY.md`, `CODE_OF_CONDUCT.md`), and funding configuration.

### `PolishDraft`
A non-destructive, previewable set of proposed improvements for a `Repository` (e.g., missing README sections, `LICENSE`, or `.github/FUNDING.yml`) generated in draft mode before any live mutation.

### `CoffeeConfig`
A config-driven structure holding optional Buy Me a Coffee funding links—specifically a Stripe Payment Link (`stripe_payment_link`) and a PayPal.Me URL (`paypal_me_url`)—sourced from local config or environment variables, never hardcoded.

### `FundingManifest`
The rendered `.github/FUNDING.yml` content derived from `CoffeeConfig`, formatted for GitHub's native Sponsor/Funding button.

### `DraftGuardrail`
The safety policy enforcing that all mutating `katctl` operations default to dry-run/draft mode and require an explicit `--apply` flag before writing to GitHub.

### `AuditEntry`
An immutable log record capturing a `katctl` action (timestamp, command, target `Repository`, mode `mock`/`draft`/`apply`, and outcome) written to the local audit trail.
