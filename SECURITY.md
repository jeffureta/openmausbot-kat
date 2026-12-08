# Security Policy

## Supported Versions

| Version | Supported |
| ------- | --------- |
| `main`  | Yes       |

## Reporting a Vulnerability

If you discover a security vulnerability in `openmausbot-kat`, please **do not** open a public issue. Instead, report it privately to the maintainer via GitHub Security Advisories or direct contact.

## Security Practices

- **No Embedded Secrets**: `katctl` reads credentials from environment variables (`GITHUB_TOKEN`) and local config files (`data/`, which is gitignored).
- **Draft-First Guardrails**: Live GitHub mutations are blocked unless `--apply` is explicitly passed.
- **Funding Links**: Stripe Payment Links and PayPal.Me URLs are validated and configured via `CoffeeConfig`, never hardcoded.
