"""Tests for header-based sender trust verification."""

from __future__ import annotations

from app.services.sender_trust import extract_sender_domain, is_trusted_sender

TRUSTED = {"northstar-pay.example", "acme-payments.example", "example.com"}


def test_trusted_exact_and_subdomain_pass() -> None:
    assert is_trusted_sender("payments@northstar-pay.example", TRUSTED) is True
    assert is_trusted_sender("AP Team <ap@eu.northstar-pay.example>", TRUSTED) is True


def test_uppercase_domain_passes() -> None:
    assert is_trusted_sender("Billing <AP@NORTHSTAR-PAY.EXAMPLE>", TRUSTED) is True
    assert extract_sender_domain("AP@NORTHSTAR-PAY.EXAMPLE") == "northstar-pay.example"


def test_lookalike_domain_fails() -> None:
    assert is_trusted_sender("billing@paypa1-billing.com", TRUSTED) is False
    assert is_trusted_sender("billing@n0rthstar-pay.example", TRUSTED) is False


def test_trusted_name_in_display_name_only_fails() -> None:
    assert (
        is_trusted_sender("northstar-pay.example <attacker@evil.example>", TRUSTED)
        is False
    )
    assert (
        is_trusted_sender("Acme Payments <spoof@untrusted.org>", TRUSTED)
        is False
    )


def test_prefix_or_suffix_of_different_domain_fails() -> None:
    # Suffix without dot boundary
    assert is_trusted_sender("user@evilexample.com", TRUSTED) is False
    assert is_trusted_sender("user@evilnorthstar-pay.example", TRUSTED) is False
    # Prefix of a different domain
    assert is_trusted_sender("user@northstar-pay.example.evil.org", TRUSTED) is False
    assert is_trusted_sender("user@example.com.attacker.net", TRUSTED) is False


def test_missing_or_malformed_from_fails() -> None:
    for bad in (None, "", "   ", "not-an-email", "Name Only", "@example.com", "user@", "user@nodot"):
        assert is_trusted_sender(bad, TRUSTED) is False
