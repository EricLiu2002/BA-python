"""The single account, and the sign-in, sign-out and current-user endpoints.

Submitted passwords and the configured hash are never logged or echoed.
"""

from __future__ import annotations

import json
import logging

import bcrypt
from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse, Response

from bookingapp.config import ConfigError, Settings
from bookingapp.security import (
    LOGIN,
    LOGOUT,
    ME,
    SESSION_KEY,
    STORE_KEY,
    cleared_csrf_cookie,
    csrf_cookie,
    error_body,
    new_csrf_token,
)
from bookingapp.sessions import session_cookie

log = logging.getLogger(__name__)

INVALID_CREDENTIALS = "Invalid username or password"
BCRYPT_PREFIX = "{bcrypt}"
#: The well-known default password; only used to warn when it is still in place.
DEFAULT_PASSWORD = "admin"


class Account:
    """The one configured account. The username must match exactly: case-sensitive, not trimmed."""

    def __init__(self, settings: Settings) -> None:
        if not settings.password_hash.startswith(BCRYPT_PREFIX):
            raise ConfigError("BOOKINGAPP_AUTH_PASSWORD_HASH must be a {bcrypt} hash (see README)")
        self.username = settings.username
        self._hash = settings.password_hash[len(BCRYPT_PREFIX) :].encode()
        try:
            uses_default = bcrypt.checkpw(DEFAULT_PASSWORD.encode(), self._hash)
        except ValueError:
            raise ConfigError("BOOKINGAPP_AUTH_PASSWORD_HASH is not a valid {bcrypt} hash (see README)") from None
        if uses_default:
            log.warning("The default password is in use. Set BOOKINGAPP_AUTH_PASSWORD_HASH to change it (see README).")

    def __repr__(self) -> str:
        return f"Account(username={self.username!r}, password_hash=****)"

    def authenticate(self, username: object, password: object) -> bool:
        if not isinstance(username, str) or not isinstance(password, str):
            return False
        try:
            password_ok = bcrypt.checkpw(password.encode(), self._hash)
        except ValueError:  # e.g. longer than 72 bytes
            password_ok = False
        return password_ok and username == self.username


def _invalid_credentials() -> JSONResponse:
    return JSONResponse({"message": INVALID_CREDENTIALS}, status_code=401)


def _error(status: int, path: str) -> Response:
    return Response(error_body(status, path), status_code=status, media_type="application/json")


def router(account: Account) -> APIRouter:
    api = APIRouter()

    @api.post(LOGIN)
    async def login(request: Request) -> Response:
        if not request.headers.get("content-type", "").lower().startswith("application/json"):
            return _error(415, LOGIN)
        try:
            body = json.loads(await request.body())
        except ValueError:
            return _error(400, LOGIN)
        if not isinstance(body, dict) or not account.authenticate(body.get("username"), body.get("password")):
            return _invalid_credentials()

        store = request.scope[STORE_KEY]
        old = request.scope[SESSION_KEY]
        # A new session id on every sign-in, so an id known before sign-in is useless after it.
        if old is not None:
            store.invalidate(old.id)
        session = store.create(account.username)
        response = JSONResponse({"username": account.username})
        response.headers.append("set-cookie", session_cookie(session.id))
        # Likewise, a fresh CSRF token for the signed-in session.
        response.headers.append("set-cookie", csrf_cookie(new_csrf_token()))
        return response

    @api.post(LOGOUT)
    async def logout(request: Request) -> Response:
        session = request.scope[SESSION_KEY]
        if session is not None:
            request.scope[STORE_KEY].invalidate(session.id)
        response = Response(status_code=204)
        response.headers.append("set-cookie", cleared_csrf_cookie())
        return response

    @api.get(ME)
    async def me(request: Request) -> Response:
        session = request.scope[SESSION_KEY]
        if session is None:
            return Response(status_code=401)
        return JSONResponse({"username": session.username})

    return api
