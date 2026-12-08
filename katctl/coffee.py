from __future__ import annotations

import json
import os
import re
import urllib.parse
import urllib.request
from typing import Protocol, runtime_checkable

COFFEE_START_MARKER = "<!-- kat:coffee:start -->"
COFFEE_END_MARKER = "<!-- kat:coffee:end -->"

_STRIPE_URL_RE = re.compile(r"^https://(?:buy|donate)\.stripe\.com/[A-Za-z0-9_/?=&-]+$")
_PAYPAL_URL_RE = re.compile(
    r"^https://(?:paypal\.me|www\.paypal\.com/paypalme)/[A-Za-z0-9._-]+/?$"
)


class CoffeeValidationError(ValueError):
    """Raised when a sponsorship or payment URL/input fails validation."""


def validate_stripe_url(url: str) -> str:
    """Validate a Stripe Payment Link or Donation URL."""
    cleaned = (url or "").strip()
    if not cleaned or not _STRIPE_URL_RE.match(cleaned):
        raise CoffeeValidationError(
            "Stripe URL must start with https://buy.stripe.com/ or https://donate.stripe.com/"
        )
    return cleaned


def validate_paypal_url(url: str) -> str:
    """Validate a PayPal.me URL."""
    cleaned = (url or "").strip()
    if not cleaned or not _PAYPAL_URL_RE.match(cleaned):
        raise CoffeeValidationError(
            "PayPal URL must match https://paypal.me/<handle> or https://www.paypal.com/paypalme/<handle>"
        )
    return cleaned


def render_funding_yml(stripe_url: str = "", paypal_url: str = "") -> str:
    """Render .github/FUNDING.yml content from validated sponsorship URLs."""
    custom_urls: list[str] = []
    if stripe_url:
        custom_urls.append(validate_stripe_url(stripe_url))
    if paypal_url:
        custom_urls.append(validate_paypal_url(paypal_url))
    if not custom_urls:
        raise CoffeeValidationError("At least one of stripe_url or paypal_url is required.")

    lines = ["# Managed by katctl", "custom:"]
    for url in custom_urls:
        lines.append(f"  - {url}")
    return "\n".join(lines) + "\n"


def render_readme_coffee_block(
    stripe_url: str = "",
    paypal_url: str = "",
    label: str = "Buy Me a Coffee",
) -> str:
    """Render an idempotent README sponsorship block wrapped in kat markers."""
    links: list[str] = []
    if stripe_url:
        s_url = validate_stripe_url(stripe_url)
        links.append(f"- [Stripe]({s_url})")
    if paypal_url:
        p_url = validate_paypal_url(paypal_url)
        links.append(f"- [PayPal]({p_url})")
    if not links:
        raise CoffeeValidationError("At least one of stripe_url or paypal_url is required.")

    heading = f"### {label.strip() or 'Buy Me a Coffee'}"
    body = "\n".join(links)
    return f"{COFFEE_START_MARKER}\n{heading}\n\n{body}\n{COFFEE_END_MARKER}"


def upsert_managed_block(
    content: str,
    start_marker: str,
    end_marker: str,
    block: str,
) -> str:
    """Insert or replace a marker-delimited block in text idempotently."""
    pattern = re.compile(
        re.escape(start_marker) + r".*?" + re.escape(end_marker),
        re.DOTALL,
    )
    if pattern.search(content):
        return pattern.sub(block, content, count=1)
    stripped = content.rstrip()
    if not stripped:
        return block + "\n"
    return f"{stripped}\n\n{block}\n"


@runtime_checkable
class StripeTransport(Protocol):
    """Protocol for Stripe payment link creation and tip listing."""

    def create_payment_link(
        self, name: str, amount_cents: int, currency: str = "usd"
    ) -> dict:
        ...

    def list_recent_tips(self, limit: int = 20) -> list[dict]:
        ...


class LiveStripeTransport:
    """Live Stripe REST API transport using stdlib urllib."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str = "https://api.stripe.com/v1",
    ) -> None:
        self.api_key = api_key or os.environ.get("STRIPE_API_KEY", "")
        self.base_url = base_url.rstrip("/")

    def _request(self, method: str, path: str, data: dict | None = None) -> dict:
        if not self.api_key:
            raise CoffeeValidationError("STRIPE_API_KEY is not configured.")
        url = f"{self.base_url}{path}"
        body = urllib.parse.urlencode(data).encode("utf-8") if data else None
        req = urllib.request.Request(
            url,
            data=body,
            method=method,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/x-www-form-urlencoded",
            },
        )
        with urllib.request.urlopen(req, timeout=15) as resp:
            return json.loads(resp.read().decode("utf-8"))

    def create_payment_link(
        self, name: str, amount_cents: int, currency: str = "usd"
    ) -> dict:
        if amount_cents <= 0:
            raise CoffeeValidationError("amount_cents must be positive.")
        price = self._request(
            "POST",
            "/prices",
            {
                "currency": currency.lower(),
                "unit_amount": str(amount_cents),
                "product_data[name]": name,
            },
        )
        link = self._request(
            "POST",
            "/payment_links",
            {
                "line_items[0][price]": price["id"],
                "line_items[0][quantity]": "1",
            },
        )
        return {
            "id": link.get("id", ""),
            "url": link.get("url", ""),
            "name": name,
            "amount_cents": amount_cents,
            "currency": currency.lower(),
        }

    def list_recent_tips(self, limit: int = 20) -> list[dict]:
        payload = self._request("GET", f"/payment_intents?limit={int(limit)}")
        items = payload.get("data", [])
        return [
            {
                "id": item.get("id", ""),
                "amount_cents": item.get("amount", 0),
                "currency": item.get("currency", "usd"),
                "status": item.get("status", ""),
                "created": item.get("created", 0),
            }
            for item in items
        ]


class MockStripeTransport:
    """In-memory deterministic Stripe transport for tests and offline mode."""

    def __init__(self) -> None:
        self._links: list[dict] = []
        self._tips: list[dict] = [
            {
                "id": "pi_mock_1",
                "amount_cents": 500,
                "currency": "usd",
                "status": "succeeded",
                "created": 1700000000,
            }
        ]

    def create_payment_link(
        self, name: str, amount_cents: int, currency: str = "usd"
    ) -> dict:
        if amount_cents <= 0:
            raise CoffeeValidationError("amount_cents must be positive.")
        idx = len(self._links) + 1
        link = {
            "id": f"plink_mock_{idx}",
            "url": f"https://buy.stripe.com/mock_{idx}",
            "name": name,
            "amount_cents": amount_cents,
            "currency": currency.lower(),
        }
        self._links.append(link)
        return dict(link)

    def list_recent_tips(self, limit: int = 20) -> list[dict]:
        return [dict(t) for t in self._tips[:limit]]
