# Contributing to openmausbot-kat

Thank you for contributing to `openmausbot-kat` (`katctl`)!

## Development Setup

1. Clone the repository and create a virtual environment:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```
2. Install in editable mode (optional):
   ```bash
   pip install -e .
   ```
3. Run the test suite:
   ```bash
   python3 -m unittest discover -s tests -v
   ```

## Guidelines

- **Strict Draft-First Guardrails**: Any feature that modifies GitHub repositories must default to draft/dry-run mode and require explicit `--apply` confirmation.
- **No Secrets**: Never commit `.env` files, GitHub tokens, Stripe keys, or personal PayPal/Stripe URLs. Use config-driven placeholders.
- **Ubiquitous Language**: Follow the canonical domain terms in `docs/ubiquitous-language.md`.
- **Tests**: Add unit tests for all new behavior using the offline mock client so the suite remains fast and deterministic.
