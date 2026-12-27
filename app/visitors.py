"""Anonymous demo visitors: a signed cookie, its CSRF token, and the client's IP."""

from __future__ import annotations

import hashlib
import hmac
import ipaddress
import os
import secrets
from dataclasses import dataclass

from app import config

COOKIE_NAME = "radar_visitor"
COOKIE_SECONDS = 30 * 24 * 60 * 60
MIN_SECRET_LENGTH = 32


@dataclass(frozen=True)
class Principal:
    """Who a request is, as established by the server."""

    is_owner: bool
    visitor_id: str = ""
    ip: str = ""


def secret() -> str | None:
    """None disables public runs: without a stable key, identities cannot be trusted."""
    value = os.getenv("VISITOR_SECRET", "")
    return value if len(value) >= MIN_SECRET_LENGTH else None


def keyed_hash(purpose: str, value: str) -> str:
    return hmac.new((secret() or "").encode(), f"{purpose}:{value}".encode(), hashlib.sha256).hexdigest()


def new_cookie() -> str:
    visitor_id = secrets.token_hex(16)
    return f"{visitor_id}.{keyed_hash('cookie', visitor_id)}"


def read_cookie(value: str | None) -> str | None:
    """The visitor ID, only if this server signed it."""
    if not secret() or not value:
        return None
    visitor_id, _, signature = value.partition(".")
    if not visitor_id or not hmac.compare_digest(signature.encode(), keyed_hash("cookie", visitor_id).encode()):
        return None
    return visitor_id


def csrf_for(visitor_id: str) -> str:
    return keyed_hash("csrf", visitor_id)


def trusted_proxy_hops() -> int:
    # Vercel overwrites X-Forwarded-For with the client's address, so one hop can be trusted there.
    default = "1" if config.serverless() else "0"
    try:
        return max(0, int(os.getenv("TRUSTED_PROXY_HOPS", "").strip() or default))
    except ValueError:
        return 0


def client_ip(forwarded_for: str, peer: str) -> str:
    """With N trusted proxies, the Nth X-Forwarded-For entry from the right; otherwise the peer.

    Entries to the left of that are whatever the client chose to send. IPv6 is grouped by /64.
    """
    address = peer
    hops = trusted_proxy_hops()
    if hops:
        entries = [entry.strip() for entry in forwarded_for.split(",") if entry.strip()]
        if len(entries) >= hops:
            address = entries[-hops]
    try:
        parsed = ipaddress.ip_address(address)
    except ValueError:
        return "unknown"
    if parsed.version == 6:
        if parsed.ipv4_mapped:
            return str(parsed.ipv4_mapped)
        return str(ipaddress.ip_network(f"{parsed}/64", strict=False).network_address)
    return str(parsed)
