"""Server-side sessions, kept in memory: a restart signs everyone out.

A session expires after 30 minutes without a request. Each sign-in gets a new id, and
signing out removes the session, so an old cookie no longer grants access.
"""

from __future__ import annotations

import secrets
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass

SESSION_COOKIE = "JSESSIONID"
IDLE_TIMEOUT_SECONDS = 30 * 60


@dataclass
class Session:
    id: str
    username: str
    last_seen: float


class SessionStore:
    def __init__(self, timeout: float = IDLE_TIMEOUT_SECONDS, clock: Callable[[], float] = time.monotonic) -> None:
        self._timeout = timeout
        self._clock = clock
        self._sessions: dict[str, Session] = {}
        self._lock = threading.Lock()

    def create(self, username: str) -> Session:
        with self._lock:
            self._purge_expired()
            session = Session(secrets.token_urlsafe(32), username, self._clock())
            self._sessions[session.id] = session
            return session

    def get(self, session_id: str | None) -> Session | None:
        """The live session with this id, which counts as activity; None if unknown or expired."""
        if not session_id:
            return None
        with self._lock:
            session = self._sessions.get(session_id)
            if session is None:
                return None
            now = self._clock()
            if now - session.last_seen > self._timeout:
                del self._sessions[session_id]
                return None
            session.last_seen = now
            return session

    def invalidate(self, session_id: str | None) -> None:
        if session_id:
            with self._lock:
                self._sessions.pop(session_id, None)

    def _purge_expired(self) -> None:
        now = self._clock()
        for sid in [sid for sid, s in self._sessions.items() if now - s.last_seen > self._timeout]:
            del self._sessions[sid]


def session_cookie(session_id: str) -> str:
    """Not readable by page scripts, and only sent with same-site requests."""
    return f"{SESSION_COOKIE}={session_id}; Path=/; HttpOnly; SameSite=Lax"
