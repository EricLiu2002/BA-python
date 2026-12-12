"""Sign-in and CSRF checks for every request, in the order the frontend relies on.

1. The session is looked up from its cookie.
2. A browser without an ``XSRF-TOKEN`` cookie is given one on whatever response it gets,
   including a 401, so the UI can ask ``/api/auth/me`` for a token before signing in.
3. Every state-changing request must echo that token in ``X-XSRF-TOKEN``, or it gets 403.
4. Without a session, everything but the sign-in endpoints gets an empty 401.
"""

from __future__ import annotations

import json
import secrets
import uuid
from datetime import UTC, datetime
from http import HTTPStatus

from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from bookingapp.sessions import SESSION_COOKIE, SessionStore

CSRF_COOKIE = "XSRF-TOKEN"
CSRF_HEADER = "x-xsrf-token"
LOGIN = "/api/auth/login"
LOGOUT = "/api/auth/logout"
ME = "/api/auth/me"
PUBLIC_PATHS = frozenset({LOGIN, LOGOUT, ME})
SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS", "TRACE"})

#: Keys in the ASGI scope through which the auth routes read and change the request's state.
SESSION_KEY = "bookingapp.session"
STORE_KEY = "bookingapp.sessions"


def new_csrf_token() -> str:
    return str(uuid.uuid4())


def csrf_cookie(token: str) -> str:
    """Readable by page scripts on purpose: the UI copies it into the request header."""
    return f"{CSRF_COOKIE}={token}; Path=/"


def cleared_csrf_cookie() -> str:
    return f"{CSRF_COOKIE}=; Expires=Thu, 01 Jan 1970 00:00:10 GMT; Path=/"


def error_body(status: int, path: str) -> bytes:
    """The JSON error body the previous backend sent for 400, 403 and 415 responses."""
    now = datetime.now(UTC)
    return json.dumps(
        {
            "timestamp": f"{now:%Y-%m-%dT%H:%M:%S}.{now.microsecond // 1000:03d}Z",
            "status": status,
            "error": HTTPStatus(status).phrase,
            "path": path,
        },
        separators=(",", ":"),
    ).encode()


class SecurityMiddleware:
    def __init__(self, app: ASGIApp, sessions: SessionStore) -> None:
        self.app = app
        self.sessions = sessions

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        conn = HTTPConnection(scope)
        path = scope["path"]
        session = self.sessions.get(conn.cookies.get(SESSION_COOKIE))
        scope[SESSION_KEY] = session
        scope[STORE_KEY] = self.sessions

        token = conn.cookies.get(CSRF_COOKIE)
        issued = None if token else new_csrf_token()

        async def send_with_token(message: Message) -> None:
            # Hand out a token unless the route already set or cleared one (sign-in, sign-out).
            if issued and message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                if not any(v.startswith(f"{CSRF_COOKIE}=") for v in headers.getlist("set-cookie")):
                    headers.append("set-cookie", csrf_cookie(issued))
            await send(message)

        if scope["method"] not in SAFE_METHODS:
            sent = conn.headers.get(CSRF_HEADER)
            if not (token and sent and secrets.compare_digest(token.encode(), sent.encode())):
                await _respond(send_with_token, 403, error_body(403, path))
                return

        if session is None and path not in PUBLIC_PATHS:
            await _respond(send_with_token, 401, b"")
            return

        await self.app(scope, receive, send_with_token)


async def _respond(send: Send, status: int, body: bytes) -> None:
    headers = [(b"content-type", b"application/json")] if body else []
    headers.append((b"content-length", str(len(body)).encode()))
    await send({"type": "http.response.start", "status": status, "headers": headers})
    await send({"type": "http.response.body", "body": body})
