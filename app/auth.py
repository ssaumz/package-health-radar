"""Single-owner authentication, CSRF and Origin checks, and request body limits.

Reading is public. Every request that is not GET, HEAD or OPTIONS needs the owner's
session, so a new write route is protected without having to remember to do it.

Sessions live in memory: one server process, and a restart signs the owner out.
"""

from __future__ import annotations

import hashlib
import hmac
import json
import os
import secrets
import threading
import time
from collections import deque
import re
from typing import Any
from urllib.parse import urlsplit

from fastapi import APIRouter, Body, HTTPException, Request, Response
from starlette.requests import cookie_parser

from app import config, quota, visitors
from app.errors import CodedError

COOKIE_NAME = "radar_session"
CSRF_HEADER = "x-csrf-token"
LOGIN_PATH = "/api/auth/login"
MIN_PASSWORD_LENGTH = 12
SESSION_SECONDS = 12 * 60 * 60
MAX_SESSIONS = 20
MAX_LOGIN_FAILURES = 10
LOGIN_WINDOW_SECONDS = 300
MAX_BODY_BYTES = 16 * 1024
MAX_IMPORT_BODY_BYTES = 2 * 1024 * 1024
SAFE_METHODS = {"GET", "HEAD", "OPTIONS"}
# The only writes a visitor may make. Both are quota limited and save nothing for visitors.
PUBLIC_POST = re.compile(r"/api/package/[^/]+/(?:check|discussions)")
LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
DEV_SERVER_ORIGINS = {"http://127.0.0.1:5173", "http://localhost:5173"}

_lock = threading.Lock()
_sessions: dict[str, tuple[str, float]] = {}  # token digest -> (csrf token, expiry)
_login_failures: dict[str, deque[float]] = {}


def _digest(value: str) -> str:
    return hashlib.sha256(value.encode()).hexdigest()


def owner_password() -> str | None:
    """The configured password, or None if owner access is disabled."""
    if config.serverless():  # sessions and saved data would not survive between instances
        return None
    password = os.getenv("OWNER_PASSWORD", "")
    return password if len(password) >= MIN_PASSWORD_LENGTH else None


def reset_state() -> None:
    with _lock:
        _sessions.clear()
        _login_failures.clear()


def _session(token: str | None) -> str | None:
    """CSRF token of a live session."""
    if not token or not owner_password():
        return None
    with _lock:
        entry = _sessions.get(_digest(token))
        if entry and entry[1] > time.time():
            return entry[0]
        _sessions.pop(_digest(token), None)
    return None


def _is_loopback(host_header: str) -> bool:
    return urlsplit(f"//{host_header}").hostname in LOOPBACK_HOSTS


def origin_allowed(origin: str, host_header: str) -> bool:
    """ALLOWED_ORIGINS if set; otherwise same host (plus the Vite dev server on loopback)."""
    if not origin:
        return False
    configured = {o.strip().rstrip("/") for o in os.getenv("ALLOWED_ORIGINS", "").split(",") if o.strip()}
    if configured:
        return origin in configured
    if urlsplit(origin).netloc == host_header:
        return True
    # A rewrite may change Host on Vercel; these names are set by the platform, not the caller.
    if config.serverless() and origin.startswith("https://") and urlsplit(origin).netloc in {
        os.getenv(name) for name in ("VERCEL_URL", "VERCEL_BRANCH_URL", "VERCEL_PROJECT_PRODUCTION_URL")
    } - {None, ""}:
        return True
    return _is_loopback(host_header) and origin in DEV_SERVER_ORIGINS


async def _reject(send, status: int, detail: str) -> None:
    body = json.dumps({"detail": detail}).encode()
    await send({
        "type": "http.response.start",
        "status": status,
        "headers": [(b"content-type", b"application/json"), (b"content-length", str(len(body)).encode())],
    })
    await send({"type": "http.response.body", "body": body})


def _headers(scope) -> dict[str, str]:
    return {k.decode("latin-1").lower(): v.decode("latin-1") for k, v in scope["headers"]}


class OwnerGuard:
    """Rejects unauthorized writes from the headers alone, before any body is read."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http" or scope["method"] in SAFE_METHODS:
            return await self.app(scope, receive, send)
        headers = _headers(scope)
        if not origin_allowed(headers.get("origin", ""), headers.get("host", "")):
            return await _reject(send, 403, "Request origin is not allowed.")
        if scope["path"] == LOGIN_PATH:
            return await self.app(scope, receive, send)

        cookies = cookie_parser(headers.get("cookie", ""))
        public = scope["method"] == "POST" and PUBLIC_POST.fullmatch(scope["path"]) is not None
        if public and not cookies.get(COOKIE_NAME):
            return await self._visitor(scope, receive, send, headers, cookies)

        # An owner cookie that is no longer valid is an error, never a silent visitor.
        if not owner_password():
            return await _reject(send, 503, "Owner access is not configured. Set OWNER_PASSWORD and restart.")
        csrf = _session(cookies.get(COOKIE_NAME))
        if csrf is None:
            return await _reject(send, 401, "Sign in as the owner to do this.")
        if not hmac.compare_digest(headers.get(CSRF_HEADER, "").encode(), csrf.encode()):
            return await _reject(send, 403, "Missing or invalid CSRF token. Reload the page and try again.")
        scope.setdefault("state", {})["principal"] = visitors.Principal(is_owner=True)
        return await self.app(scope, receive, send)

    async def _visitor(self, scope, receive, send, headers, cookies) -> None:
        if not visitors.secret():
            return await _reject(send, 503, "The public demo is not enabled on this server.")
        visitor_id = visitors.read_cookie(cookies.get(visitors.COOKIE_NAME))
        if not visitor_id:
            return await _reject(send, 403, "Reload the page to start a demo session.")
        if not hmac.compare_digest(headers.get(CSRF_HEADER, "").encode(), visitors.csrf_for(visitor_id).encode()):
            return await _reject(send, 403, "Missing or invalid CSRF token. Reload the page and try again.")
        peer = scope["client"][0] if scope.get("client") else ""
        forwarded = ",".join(v.decode("latin-1") for k, v in scope["headers"] if k.lower() == b"x-forwarded-for")
        scope.setdefault("state", {})["principal"] = visitors.Principal(
            is_owner=False, visitor_id=visitor_id, ip=visitors.client_ip(forwarded, peer)
        )
        return await self.app(scope, receive, send)


class BodyLimit:
    """Caps request bodies, including chunked ones, before anything parses them."""

    def __init__(self, app) -> None:
        self.app = app

    async def __call__(self, scope, receive, send) -> None:
        if scope["type"] != "http":
            return await self.app(scope, receive, send)
        limit = MAX_IMPORT_BODY_BYTES if scope["path"] == "/api/import-manifest" else MAX_BODY_BYTES
        declared = _headers(scope).get("content-length", "")
        if declared.isdigit() and int(declared) > limit:
            return await _reject(send, 413, "The request is too large.")

        messages, size = [], 0
        while True:
            message = await receive()
            messages.append(message)
            size += len(message.get("body", b""))
            if size > limit:
                return await _reject(send, 413, "The request is too large.")
            if message["type"] != "http.request" or not message.get("more_body"):
                break

        async def replay():
            return messages.pop(0) if messages else await receive()

        return await self.app(scope, replay, send)


router = APIRouter(prefix="/api/auth")


def _secure_cookie(request: Request) -> bool:
    # Plain HTTP is only for local use. Behind a proxy the scheme seen here may be http.
    return not _is_loopback(request.headers.get("host", ""))


@router.get("/session")
def session_state(request: Request, response: Response) -> dict[str, Any]:
    """Who the caller is, the CSRF token to use, and today's remaining quota."""
    response.headers["Cache-Control"] = "no-store"
    token = request.cookies.get(COOKIE_NAME)
    csrf = _session(token)
    if token and csrf is None:  # stale after expiry or restart; drop it so demo use works
        response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="strict", secure=_secure_cookie(request))

    principal = visitors.Principal(is_owner=True) if csrf else None
    if principal is None and visitors.secret() and quota.enforceable():
        visitor_id = visitors.read_cookie(request.cookies.get(visitors.COOKIE_NAME))
        if not visitor_id:
            cookie = visitors.new_cookie()
            visitor_id = visitors.read_cookie(cookie)
            response.set_cookie(
                visitors.COOKIE_NAME, cookie, max_age=visitors.COOKIE_SECONDS, path="/",
                httponly=True, samesite="strict", secure=_secure_cookie(request),
            )
        csrf = visitors.csrf_for(visitor_id)
        peer = request.client.host if request.client else ""
        forwarded = ",".join(request.headers.getlist("x-forwarded-for"))
        principal = visitors.Principal(False, visitor_id, visitors.client_ip(forwarded, peer))

    remaining = None
    if principal:
        try:
            remaining = {
                action: quota.status(principal, action) for action in (quota.CHECK, quota.AI)
            } | {"reset_at": quota.reset_time(quota.utcnow()).isoformat()}
        except CodedError:  # the usage store is down: offer nothing that could not be limited
            principal = None
    owner = bool(principal and principal.is_owner)
    return {
        "configured": owner_password() is not None,
        "authenticated": owner,
        "demo": bool(principal) and not owner,
        "csrf_token": csrf,
        "quota": remaining,
    }


@router.post("/login")
def login(request: Request, response: Response, payload: dict[str, Any] = Body(...)) -> dict[str, Any]:
    password = owner_password()
    if not password:
        raise HTTPException(status_code=503, detail="Owner access is not configured. Set OWNER_PASSWORD and restart.")
    client = request.client.host if request.client else "unknown"
    now = time.time()
    with _lock:
        failures = _login_failures.setdefault(client, deque())
        while failures and failures[0] <= now - LOGIN_WINDOW_SECONDS:
            failures.popleft()
        if len(failures) >= MAX_LOGIN_FAILURES:
            raise HTTPException(status_code=429, detail="Too many sign-in attempts. Try again in a few minutes.")
        attempt = payload.get("password")
        if not isinstance(attempt, str) or not hmac.compare_digest(_digest(attempt), _digest(password)):
            failures.append(now)
            raise HTTPException(status_code=401, detail="Incorrect password.")
        failures.clear()
        for key in [k for k, (_, expiry) in _sessions.items() if expiry <= now]:
            del _sessions[key]
        while len(_sessions) >= MAX_SESSIONS:
            del _sessions[next(iter(_sessions))]
        token, csrf = secrets.token_urlsafe(32), secrets.token_urlsafe(32)
        _sessions[_digest(token)] = (csrf, now + SESSION_SECONDS)
    response.set_cookie(
        COOKIE_NAME, token, max_age=SESSION_SECONDS, path="/",
        httponly=True, samesite="strict", secure=_secure_cookie(request),
    )
    return {"configured": True, "authenticated": True, "csrf_token": csrf}


@router.post("/logout")
def logout(request: Request, response: Response) -> dict[str, Any]:
    token = request.cookies.get(COOKIE_NAME)
    if token:
        with _lock:
            _sessions.pop(_digest(token), None)
    response.delete_cookie(COOKIE_NAME, path="/", httponly=True, samesite="strict", secure=_secure_cookie(request))
    return {"configured": True, "authenticated": False, "csrf_token": None}
