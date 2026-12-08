from __future__ import annotations

import unittest

from katctl.coffee import (
    COFFEE_END_MARKER,
    COFFEE_START_MARKER,
    CoffeeValidationError,
    MockStripeTransport,
    StripeTransport,
    render_funding_yml,
    render_readme_coffee_block,
    upsert_managed_block,
    validate_paypal_url,
    validate_stripe_url,
)


class TestCoffeeValidation(unittest.TestCase):
    def test_validate_stripe_url_accepts_buy_and_donate(self) -> None:
        self.assertEqual(
            validate_stripe_url("https://buy.stripe.com/test_123"),
            "https://buy.stripe.com/test_123",
        )
        self.assertEqual(
            validate_stripe_url("https://donate.stripe.com/abc_456"),
            "https://donate.stripe.com/abc_456",
        )

    def test_validate_stripe_url_rejects_invalid(self) -> None:
        for bad in [
            "",
            "http://buy.stripe.com/test_123",
            "https://example.com/pay",
            "https://buy.stripe.com/",
            "not-a-url",
        ]:
            with self.subTest(bad=bad):
                with self.assertRaises(CoffeeValidationError):
                    validate_stripe_url(bad)

    def test_validate_paypal_url_accepts_both_formats(self) -> None:
        self.assertEqual(
            validate_paypal_url("https://paypal.me/jeffureta"),
            "https://paypal.me/jeffureta",
        )
        self.assertEqual(
            validate_paypal_url("https://www.paypal.com/paypalme/jeffureta"),
            "https://www.paypal.com/paypalme/jeffureta",
        )

    def test_validate_paypal_url_rejects_invalid(self) -> None:
        for bad in [
            "",
            "http://paypal.me/jeffureta",
            "https://paypal.me/",
            "https://www.paypal.com/paypalme/",
            "https://evil.com/paypalme/jeff",
        ]:
            with self.subTest(bad=bad):
                with self.assertRaises(CoffeeValidationError):
                    validate_paypal_url(bad)


class TestCoffeeRendering(unittest.TestCase):
    def test_render_funding_yml(self) -> None:
        yml = render_funding_yml(
            stripe_url="https://buy.stripe.com/abc",
            paypal_url="https://paypal.me/jeff",
        )
        self.assertIn("https://buy.stripe.com/abc", yml)
        self.assertIn("https://paypal.me/jeff", yml)

    def test_render_funding_yml_requires_at_least_one_url(self) -> None:
        with self.assertRaises(CoffeeValidationError):
            render_funding_yml()

    def test_render_readme_coffee_block_has_markers(self) -> None:
        block = render_readme_coffee_block(
            stripe_url="https://buy.stripe.com/abc",
            paypal_url="https://paypal.me/jeff",
            label="Support Me",
        )
        self.assertTrue(block.startswith(COFFEE_START_MARKER))
        self.assertTrue(block.strip().endswith(COFFEE_END_MARKER))
        self.assertIn("Support Me", block)
        self.assertIn("https://buy.stripe.com/abc", block)
        self.assertIn("https://paypal.me/jeff", block)

    def test_upsert_managed_block_appends_when_missing(self) -> None:
        original = "# My Repo\n\nHello world.\n"
        block = render_readme_coffee_block(stripe_url="https://buy.stripe.com/abc")
        updated = upsert_managed_block(
            original, COFFEE_START_MARKER, COFFEE_END_MARKER, block
        )
        self.assertIn("# My Repo", updated)
        self.assertIn(COFFEE_START_MARKER, updated)
        self.assertIn(COFFEE_END_MARKER, updated)

    def test_upsert_managed_block_is_idempotent(self) -> None:
        original = "# My Repo\n\nHello world.\n"
        block = render_readme_coffee_block(stripe_url="https://buy.stripe.com/abc")
        once = upsert_managed_block(
            original, COFFEE_START_MARKER, COFFEE_END_MARKER, block
        )
        twice = upsert_managed_block(
            once, COFFEE_START_MARKER, COFFEE_END_MARKER, block
        )
        self.assertEqual(once, twice)

    def test_upsert_managed_block_replaces_existing(self) -> None:
        block1 = render_readme_coffee_block(stripe_url="https://buy.stripe.com/one")
        block2 = render_readme_coffee_block(stripe_url="https://buy.stripe.com/two")
        doc = upsert_managed_block("# Repo\n", COFFEE_START_MARKER, COFFEE_END_MARKER, block1)
        doc2 = upsert_managed_block(doc, COFFEE_START_MARKER, COFFEE_END_MARKER, block2)
        self.assertNotIn("https://buy.stripe.com/one", doc2)
        self.assertIn("https://buy.stripe.com/two", doc2)


class TestMockStripeTransport(unittest.TestCase):
    def test_protocol_and_mock_operations(self) -> None:
        transport = MockStripeTransport()
        self.assertIsInstance(transport, StripeTransport)
        link = transport.create_payment_link("Coffee", 500, currency="usd")
        self.assertIn("url", link)
        self.assertTrue(link["url"].startswith("https://buy.stripe.com/"))
        self.assertEqual(link["amount_cents"], 500)
        self.assertEqual(link["currency"], "usd")

        tips = transport.list_recent_tips(limit=5)
        self.assertIsInstance(tips, list)
        self.assertLessEqual(len(tips), 5)


if __name__ == "__main__":
    unittest.main()
