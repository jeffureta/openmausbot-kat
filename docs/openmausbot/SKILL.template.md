# SKILL: katctl (OpenMausBot GitHub Bot)

## Purpose
Audit GitHub repositories, generate `PolishDraft` previews, and manage Buy Me a Coffee `FundingManifest` files via `katctl`.

## Commands
- **Audit (Mock)**: `python3 -m katctl --mock audit`
- **Audit (Live, Read-Only)**: `python3 -m katctl audit --owner <GITHUB_OWNER>`
- **Polish (Draft)**: `python3 -m katctl polish <OWNER>/<REPO>`
- **Polish (Apply)**: `python3 -m katctl polish <OWNER>/<REPO> --apply`
- **Coffee Preview**: `python3 -m katctl coffee preview`
- **Coffee Apply**: `python3 -m katctl coffee apply <OWNER>/<REPO> --apply`

## Environment Variables
- `GITHUB_TOKEN`: GitHub Personal Access Token (required only for live mode without `--mock`).
- `KAT_STRIPE_LINK`: Optional Stripe Payment Link placeholder/URL.
- `KAT_PAYPAL_URL`: Optional PayPal.Me URL.
