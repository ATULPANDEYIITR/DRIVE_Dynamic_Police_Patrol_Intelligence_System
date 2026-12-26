"""Single-administrator password authentication and in-memory browser sessions."""

from __future__ import annotations

import argparse
import hashlib
import hmac
import getpass
import os
import secrets
import sys
import threading
import time
from collections import OrderedDict


PBKDF2_ITERATIONS = 600_000
MIN_PBKDF2_ITERATIONS = 200_000
MAX_PBKDF2_ITERATIONS = 2_000_000
PASSWORD_MIN_LENGTH = 12
PASSWORD_MAX_LENGTH = 1024
SESSION_TTL_SECONDS = 1800
MAX_SESSIONS = 1024
MAX_LOGIN_TOKENS = 2048


class AuthenticationError(ValueError):
    """Raised for invalid authentication configuration or credentials."""


def hash_password(password: str, *, iterations: int = PBKDF2_ITERATIONS) -> str:
    """Create a portable PBKDF2-SHA256 password hash for environment configuration."""
    if not isinstance(password, str) or not PASSWORD_MIN_LENGTH <= len(password) <= PASSWORD_MAX_LENGTH:
        raise AuthenticationError(
            f"Password must contain between {PASSWORD_MIN_LENGTH} and {PASSWORD_MAX_LENGTH} characters."
        )
    if (
        isinstance(iterations, bool)
        or not isinstance(iterations, int)
        or not MIN_PBKDF2_ITERATIONS <= iterations <= MAX_PBKDF2_ITERATIONS
    ):
        raise AuthenticationError("PBKDF2 iteration count is outside the supported range.")
    salt = secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt, iterations, dklen=32
    )
    return f"pbkdf2_sha256:{iterations}:{salt.hex()}:{digest.hex()}"


def _parse_password_hash(encoded: str) -> tuple[int, bytes, bytes]:
    if not isinstance(encoded, str):
        raise AuthenticationError("DRIVE_ADMIN_PASSWORD_HASH must be a string.")
    parts = encoded.split(":")
    if len(parts) != 4 or parts[0] != "pbkdf2_sha256":
        raise AuthenticationError(
            "DRIVE_ADMIN_PASSWORD_HASH must be generated with 'python -m drive.auth hash-password'."
        )
    try:
        iterations = int(parts[1])
        salt = bytes.fromhex(parts[2])
        digest = bytes.fromhex(parts[3])
    except (TypeError, ValueError) as exc:
        raise AuthenticationError("DRIVE_ADMIN_PASSWORD_HASH is malformed.") from exc
    if not MIN_PBKDF2_ITERATIONS <= iterations <= MAX_PBKDF2_ITERATIONS:
        raise AuthenticationError("DRIVE_ADMIN_PASSWORD_HASH uses an unsupported work factor.")
    if len(salt) < 16 or len(salt) > 64 or len(digest) != 32:
        raise AuthenticationError("DRIVE_ADMIN_PASSWORD_HASH has invalid salt or digest length.")
    return iterations, salt, digest


def verify_password(password: str, encoded_hash: str) -> bool:
    """Verify a password with constant-time digest comparison."""
    try:
        iterations, salt, expected = _parse_password_hash(encoded_hash)
    except AuthenticationError:
        return False
    if not isinstance(password, str) or len(password) > PASSWORD_MAX_LENGTH:
        password = "\0" * PASSWORD_MIN_LENGTH
    try:
        password_bytes = password.encode("utf-8")
    except UnicodeEncodeError:
        password_bytes = b"invalid-unicode-password"
    actual = hashlib.pbkdf2_hmac(
        "sha256", password_bytes, salt, iterations, dklen=len(expected)
    )
    return hmac.compare_digest(actual, expected)


class SessionManager:
    """Bounded server-side sessions; only SHA-256 token digests are retained."""

    def __init__(
        self,
        password_hash: str | None,
        *,
        username: str = "admin",
        session_ttl: int = SESSION_TTL_SECONDS,
        max_sessions: int = MAX_SESSIONS,
        clock=time.monotonic,
    ):
        self.enabled = bool(password_hash)
        if self.enabled:
            _parse_password_hash(password_hash)
        if (
            not isinstance(username, str)
            or not username
            or len(username) > 128
            or any(ord(char) < 33 or ord(char) == 127 for char in username)
        ):
            raise AuthenticationError("DRIVE_ADMIN_USERNAME must contain 1–128 visible characters.")
        if isinstance(session_ttl, bool) or not isinstance(session_ttl, int) or not 60 <= session_ttl <= 86_400:
            raise AuthenticationError("Session lifetime must be between 60 and 86400 seconds.")
        if isinstance(max_sessions, bool) or not isinstance(max_sessions, int) or max_sessions < 1:
            raise AuthenticationError("max_sessions must be a positive integer.")
        self.username = username
        self.password_hash = password_hash
        self.session_ttl = session_ttl
        self.max_sessions = max_sessions
        self._clock = clock
        self._sessions: OrderedDict[str, dict] = OrderedDict()
        self._login_tokens: OrderedDict[str, float] = OrderedDict()
        self._lock = threading.RLock()

    @staticmethod
    def _digest(token: str) -> str:
        return hashlib.sha256(token.encode("utf-8")).hexdigest()

    def issue_login_token(self) -> str:
        """Issue a one-use pre-authentication CSRF token."""
        token = secrets.token_urlsafe(32)
        now = self._clock()
        with self._lock:
            for key, expires_at in list(self._login_tokens.items()):
                if expires_at <= now:
                    self._login_tokens.pop(key, None)
            if len(self._login_tokens) >= MAX_LOGIN_TOKENS:
                self._login_tokens.popitem(last=False)
            self._login_tokens[self._digest(token)] = now + 600
        return token

    def consume_login_token(self, token: str | None) -> bool:
        """Consume a one-use CSRF token before attempting a login."""
        if not isinstance(token, str) or not token or len(token) > 128:
            return False
        now = self._clock()
        with self._lock:
            expires_at = self._login_tokens.pop(self._digest(token), None)
            return expires_at is not None and expires_at > now

    def authenticate(self, username: str, password: str) -> tuple[str, dict]:
        """Validate credentials and create a new administrator session."""
        if not self.enabled:
            raise AuthenticationError("Authentication is not configured.")
        try:
            username_bytes = username.encode("utf-8") if isinstance(username, str) else b""
        except UnicodeEncodeError:
            username_bytes = b"invalid-unicode-username"
        valid_username = hmac.compare_digest(
            username_bytes, self.username.encode("utf-8")
        )
        valid_password = verify_password(password, self.password_hash)
        if not (valid_username and valid_password):
            raise AuthenticationError("Invalid username or password.")

        session_token = secrets.token_urlsafe(32)
        csrf_token = secrets.token_urlsafe(32)
        now = self._clock()
        with self._lock:
            self._prune_sessions(now)
            while len(self._sessions) >= self.max_sessions:
                self._sessions.popitem(last=False)
            self._sessions[self._digest(session_token)] = {
                "username": self.username,
                "role": "administrator",
                "csrf_token": csrf_token,
                "expires_at": now + self.session_ttl,
            }
        return session_token, {
            "username": self.username,
            "role": "administrator",
            "csrf_token": csrf_token,
            "expires_in": self.session_ttl,
        }

    def _prune_sessions(self, now: float) -> None:
        for key, value in list(self._sessions.items()):
            if value["expires_at"] <= now:
                self._sessions.pop(key, None)

    def get_session(self, session_token: str | None) -> dict | None:
        if not isinstance(session_token, str) or not session_token or len(session_token) > 128:
            return None
        now = self._clock()
        key = self._digest(session_token)
        with self._lock:
            session = self._sessions.get(key)
            if session is None:
                return None
            if session["expires_at"] <= now:
                self._sessions.pop(key, None)
                return None
            session["expires_at"] = now + self.session_ttl
            self._sessions.move_to_end(key)
            return dict(session)

    def validate_csrf(self, session: dict, token: str | None) -> bool:
        if not isinstance(token, str) or not token or len(token) > 128:
            return False
        return hmac.compare_digest(session.get("csrf_token", ""), token)

    def revoke(self, session_token: str | None) -> None:
        if isinstance(session_token, str) and session_token:
            with self._lock:
                self._sessions.pop(self._digest(session_token), None)

    def clear(self) -> None:
        """Invalidate all in-memory sessions and pending login tokens."""
        with self._lock:
            self._sessions.clear()
            self._login_tokens.clear()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="python -m drive.auth",
        description="Generate a password hash for DRIVE administrator authentication.",
    )
    parser.add_argument("command", choices=("hash-password",))
    args = parser.parse_args(argv)
    del args
    try:
        first = getpass.getpass("New DRIVE administrator password: ")
        second = getpass.getpass("Confirm password: ")
        if not hmac.compare_digest(first, second):
            raise AuthenticationError("Passwords do not match.")
        print(hash_password(first))
        print(
            "Store this value as DRIVE_ADMIN_PASSWORD_HASH in a protected environment file. "
            "Do not commit the hash or the password to source control.",
            file=sys.stderr,
        )
        return 0
    except (AuthenticationError, KeyboardInterrupt) as exc:
        if isinstance(exc, KeyboardInterrupt):
            print("Password hashing cancelled.", file=sys.stderr)
        else:
            print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
