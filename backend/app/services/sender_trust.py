"""Pure-Python header-based sender trust verification.

Never relies on LLM output or email body text. Parses the raw From header
using email.utils.parseaddr, discards the display name, and checks the
lowercased domain against TRUSTED_SENDER_DOMAINS by exact or true subdomain
match.
"""

from __future__ import annotations

from email.utils import parseaddr
from typing import Iterable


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
