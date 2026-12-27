"""Shared counters and locks in Upstash Redis, over its REST API.

Serverless instances share no memory or disk, so anything that must hold across them
lives here. Without the two variables the app keeps using local SQLite.
"""

from __future__ import annotations

import json
import logging
import os
import ssl
import urllib.request
from typing import Any

import certifi

from app.errors import CodedError

logger = logging.getLogger("uvicorn.error")


def _credentials() -> tuple[str, str] | None:
    # The Vercel Marketplace integration uses KV_* names; Upstash's console uses UPSTASH_*.
    for prefix in ("UPSTASH_REDIS_REST", "KV_REST_API"):
        url, token = os.getenv(f"{prefix}_URL", ""), os.getenv(f"{prefix}_TOKEN", "")
        if url and token:
            return url.rstrip("/"), token
    return None


def configured() -> bool:
    return _credentials() is not None


def command(*args: Any) -> Any:
    """Run one Redis command. Any failure is a refusal: limits are never skipped."""
    credentials = _credentials()
    if credentials is None:
        raise unavailable()
    url, token = credentials
    request = urllib.request.Request(
        url,
        data=json.dumps([str(arg) for arg in args]).encode(),
        headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=8, context=ssl.create_default_context(cafile=certifi.where())) as response:
            return json.load(response)["result"]
    except (OSError, ValueError, KeyError) as exc:
        logger.error("Usage store request failed: %s", exc)
        raise unavailable() from exc


def unavailable() -> CodedError:
    return CodedError(503, "quota_store_unavailable", "Usage limits cannot be checked right now, so live requests are paused. Try again shortly.")
