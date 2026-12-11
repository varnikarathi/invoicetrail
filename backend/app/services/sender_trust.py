"""Pure-Python header-based sender trust verification.

Never relies on LLM output or email body text. Parses the raw From header
using email.utils.parseaddr, discards the display name, and checks the
lowercased domain against TRUSTED_SENDER_DOMAINS by exact or true subdomain
match.
"""

from __future__ import annotations

import re
from email.utils import parseaddr
from typing import Iterable

_AUTH_MECHANISM_RE = re.compile(
    r"\b(spf|dkim|dmarc)\s*=\s*(pass|fail|softfail|neutral|none|temperror|permerror)\b",
    re.IGNORECASE,
)


def extract_sender_domain(from_header: str | None) -> str | None:
    """Return the lowercased domain from a raw From header, or None if invalid."""
    if not from_header or not isinstance(from_header, str):
        return None
    _, addr = parseaddr(from_header)
    addr = addr.strip()
    if not addr or "@" not in addr:
        return None
    local, _, domain = addr.rpartition("@")
    local = local.strip()
    domain = domain.strip().lower().rstrip(".")
    if not local or not domain or " " in domain or "." not in domain:
        return None
    return domain


def is_trusted_sender(
    from_header: str | None,
    trusted_domains: Iterable[str],
) -> bool:
    """Return True iff the From address domain is an exact or true subdomain match."""
    domain = extract_sender_domain(from_header)
    if domain is None:
        return False
    normalized_trusted = {
        d.strip().lower().lstrip(".").rstrip(".")
        for d in trusted_domains
        if d and d.strip()
    }
    for trusted in normalized_trusted:
        if domain == trusted or domain.endswith(f".{trusted}"):
            return True
    return False


def parse_authentication_results(auth_header: str | None) -> tuple[bool, dict[str, str]]:
    """Parse Authentication-Results for SPF, DKIM, and DMARC.

    Missing header = untrusted (False). Passes only when SPF passes and
    (DKIM or DMARC passes), with no explicit fail/softfail.
    """
    if not auth_header or not isinstance(auth_header, str):
        return False, {}
    results: dict[str, str] = {}
    for mech, outcome in _AUTH_MECHANISM_RE.findall(auth_header):
        results[mech.lower()] = outcome.lower()
    if not results:
        return False, {}
    if any(v in {"fail", "softfail", "permerror"} for v in results.values()):
        return False, results
    spf_ok = results.get("spf") == "pass"
    dkim_or_dmarc_ok = results.get("dkim") == "pass" or results.get("dmarc") == "pass"
    return (spf_ok and dkim_or_dmarc_ok), results


def is_trusted_gmail_sender(
    from_header: str | None,
    auth_results_header: str | None,
    *,
    client_domains: Iterable[str],
    notifier_domains: Iterable[str],
) -> bool:
    """Trusted only if domain is allowlisted AND Authentication-Results passes."""
    combined = set(client_domains) | set(notifier_domains)
    if not is_trusted_sender(from_header, combined):
        return False
    auth_ok, _ = parse_authentication_results(auth_results_header)
    return auth_ok
