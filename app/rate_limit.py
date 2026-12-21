"""In-memory rate limiting for the authentication endpoints.

Counters live in this process: a restart clears them, and every instance or
worker counts on its own.
"""

import ipaddress
import logging
import math
import threading
import time
from collections import OrderedDict, deque
from collections.abc import Callable, Hashable
from dataclasses import dataclass

from fastapi import HTTPException, Request, status

from app.config import get_client_ip_header

logger = logging.getLogger("app.rate_limit")

MAX_KEYS = 10_000


@dataclass(frozen=True)
class Limit:
    max_hits: int
    window_seconds: int


LOGIN_PER_IP = Limit(10, 60)
LOGIN_FAILURES_PER_EMAIL_AND_IP = Limit(5, 15 * 60)
LOGIN_FAILURES_PER_EMAIL = Limit(50, 60 * 60)
REGISTER_PER_IP = Limit(10, 60 * 60)
ACCOUNT_DELETION_PER_IP = Limit(10, 60)
ACCOUNT_DELETION_FAILURES_PER_USER = Limit(5, 15 * 60)
PASSWORD_CHANGE_PER_IP = Limit(10, 60)
PASSWORD_CHANGE_FAILURES_PER_USER = Limit(5, 15 * 60)


@dataclass
class _Entry:
    window_seconds: int
    hits: deque[float]

    def drop_expired(self, now: float) -> None:
        while self.hits and now - self.hits[0] >= self.window_seconds:
            self.hits.popleft()


class RateLimiter:
    """Sliding window counters, kept in least recently counted order."""

    def __init__(
        self, max_keys: int = MAX_KEYS, clock: Callable[[], float] = time.monotonic
    ) -> None:
        self.max_keys = max_keys
        self.clock = clock
        self._entries: OrderedDict[Hashable, _Entry] = OrderedDict()
        # Sync endpoints run in a thread pool.
        self._lock = threading.Lock()

    def acquire(self, rules: list[tuple[Hashable, Limit]]) -> int | None:
        """Count one hit on every key, or none if any of them is at its limit.

        Returns None when counted, else the seconds to wait before retrying.
        Checking and counting happen together, so concurrent requests cannot
        all pass the check before any of them is counted.
        """
        with self._lock:
            now = self.clock()
            waits = []
            for key, limit in rules:
                entry = self._entries.get(key)
                if entry is None:
                    continue
                entry.drop_expired(now)
                if len(entry.hits) >= limit.max_hits:
                    waits.append(entry.hits[0] + limit.window_seconds - now)
            if waits:
                return max(1, math.ceil(max(waits)))

            new_keys = sum(key not in self._entries for key, _ in rules)
            if len(self._entries) + new_keys > self.max_keys:
                self._make_room(now, new_keys)
            for key, limit in rules:
                entry = self._entries.get(key)
                if entry is None:
                    entry = _Entry(limit.window_seconds, deque())
                    self._entries[key] = entry
                entry.hits.append(now)
                self._entries.move_to_end(key)
            return None

    def release(self, key: Hashable) -> None:
        """Take back the latest hit counted on a key."""
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry.hits:
                entry.hits.pop()

    def forget(self, key: Hashable) -> None:
        with self._lock:
            self._entries.pop(key, None)

    def reset(self) -> None:
        with self._lock:
            self._entries.clear()

    def _make_room(self, now: float, needed: int) -> None:
        for key, entry in list(self._entries.items()):
            entry.drop_expired(now)
            if not entry.hits:
                del self._entries[key]
        if len(self._entries) + needed <= self.max_keys:
            return

        # Free a tenth of the store at once, to avoid scanning on every request.
        target = max(0, self.max_keys - max(needed, self.max_keys // 10))
        discarded = 0
        while len(self._entries) > target:
            self._entries.popitem(last=False)
            discarded += 1
        # Keys hold IP addresses and emails: log only how many.
        logger.warning(
            "rate limit store full (%d keys): discarded the %d oldest",
            self.max_keys,
            discarded,
        )


limiter = RateLimiter()


def get_client_ip(request: Request) -> str:
    """The address limits apply to.

    The configured header is only safe if the proxy in front of the API always
    overwrites it. Without one, or if its value is not an address, the address
    of the connection is used.
    """
    header = get_client_ip_header()
    peer = request.client.host if request.client else "unknown"
    forwarded = request.headers.get(header, "") if header else ""
    return _normalize_ip(forwarded) or _normalize_ip(peer) or peer


def _normalize_ip(value: str) -> str | None:
    try:
        address = ipaddress.ip_address(value.strip())
    except ValueError:
        return None
    if address.version == 4:
        return str(address)
    if address.ipv4_mapped:
        return str(address.ipv4_mapped)
    # One client usually holds a whole /64 and can rotate within it.
    return str(ipaddress.ip_network((int(address), 64), strict=False))


def _enforce(rules: list[tuple[Hashable, Limit]]) -> None:
    retry_after = limiter.acquire(rules)
    if retry_after is not None:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="too many requests",
            headers={"Retry-After": str(retry_after)},
        )


def limit_register(request: Request) -> None:
    _enforce([(("register", get_client_ip(request)), REGISTER_PER_IP)])


def limit_login(request: Request, email: str) -> Callable[[], None]:
    """Count a login attempt; call the returned function if it succeeds.

    The attempt is counted as a failure up front, so that parallel guesses
    cannot slip through, and taken back on success.
    """
    ip = get_client_ip(request)
    pair_key = ("login-failures", email, ip)
    email_key = ("login-failures-email", email)
    _enforce(
        [
            (("login", ip), LOGIN_PER_IP),
            (pair_key, LOGIN_FAILURES_PER_EMAIL_AND_IP),
            (email_key, LOGIN_FAILURES_PER_EMAIL),
        ]
    )

    def succeeded() -> None:
        limiter.forget(pair_key)
        limiter.release(email_key)

    return succeeded


def limit_account_deletion(request: Request, user_id: int) -> Callable[[], None]:
    """Count an account deletion attempt; call the returned function if it succeeds.

    As in limit_login: counted as a failure up front and taken back on success.
    """
    user_key = ("account-deletion-failures", user_id)
    _enforce(
        [
            (("account-deletion", get_client_ip(request)), ACCOUNT_DELETION_PER_IP),
            (user_key, ACCOUNT_DELETION_FAILURES_PER_USER),
        ]
    )

    def succeeded() -> None:
        limiter.release(user_key)

    return succeeded


def limit_password_change(request: Request, user_id: int) -> Callable[[], None]:
    """Count a password change attempt; call the returned function if it succeeds.

    As in limit_account_deletion: counted as a failure up front and taken back on success.
    """
    user_key = ("password-change-failures", user_id)
    _enforce(
        [
            (("password-change", get_client_ip(request)), PASSWORD_CHANGE_PER_IP),
            (user_key, PASSWORD_CHANGE_FAILURES_PER_USER),
        ]
    )

    def succeeded() -> None:
        limiter.release(user_key)

    return succeeded
