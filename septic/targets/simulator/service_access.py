"""Bounded, station-bound browser sessions for practicing service access, not modem security."""

from http.cookies import SimpleCookie
from threading import RLock
import secrets
import time


class ServiceAccess:
    # Keep at most sixteen browser sessions in RAM; a replaced/rebooted engine invalidates them.
    def __init__(self):
        self.sessions = {}
        self.lock = RLock()

    # Bind cookies to this HTTP station even though localhost cookies are shared across ports.
    def cookie_name(self, port):
        return "monitor_service_" + str(port)

    # Expired sessions and the previous engine's sessions never authorize a service request.
    def signed_in(self, cookie, port, engine):
        with self.lock:
            now = time.monotonic()
            self.sessions = {
                k: v for k, v in self.sessions.items() if v[0] is engine and v[1] > now
            }
            jar = SimpleCookie()
            try:
                jar.load(cookie or "")
            except Exception:
                return False
            item = jar.get(self.cookie_name(port))
            return bool(engine is not None and item and item.value in self.sessions)

    # Explicit simulated sign-in creates no persistent credentials and no SMS administrator flag.
    def sign_in(self, port, engine):
        with self.lock:
            self.signed_in("", port, engine)
            if engine is None:
                raise ValueError("Monitor is not running")
            while len(self.sessions) >= 16:
                self.sessions.pop(next(iter(self.sessions)))
            token = secrets.token_urlsafe(24)
            self.sessions[token] = (engine, time.monotonic() + 1800)
            return (
                self.cookie_name(port)
                + "="
                + token
                + "; Path=/; HttpOnly; SameSite=Strict; Max-Age=1800"
            )
