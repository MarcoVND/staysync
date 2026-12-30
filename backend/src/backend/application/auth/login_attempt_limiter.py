import math
from datetime import timedelta

from backend.domain.auth import LOGIN_ATTEMPT_RETENTION_HOURS
from backend.domain.enums import LoginScope
from backend.domain.errors import TooManyLoginAttemptsError
from backend.domain.ports import Clock, LoginAttemptRepository
from backend.domain.users import normalize_email


class LoginAttemptLimiter:
    """At most `max_attempts` failed logins per (scope, email, IP) inside `window`.

    The attempts live in PostgreSQL, so every API process shares them. Used by the login of the
    hotels app (HU-01) and by the one of the admin panel (HU-34), also for its second factor.
    """

    def __init__(
        self,
        attempts: LoginAttemptRepository,
        clock: Clock,
        max_attempts: int,
        window: timedelta,
    ) -> None:
        self._attempts = attempts
        self._clock = clock
        self._max_attempts = max_attempts
        self._window = window

    async def ensure_allowed(self, scope: LoginScope, email: str, ip_address: str | None) -> None:
        """Raises TooManyLoginAttemptsError, with the time left, if the key is blocked."""
        now = self._clock.now()
        window = await self._attempts.window(
            scope, normalize_email(email), ip_address, now - self._window
        )
        if window.count >= self._max_attempts and window.oldest_attempt_at is not None:
            # The block ends when the oldest counted attempt leaves the window.
            remaining = window.oldest_attempt_at + self._window - now
            raise TooManyLoginAttemptsError(_at_least_one_minute(remaining))

    async def reserve_attempt(
        self, scope: LoginScope, key: str, ip_address: str | None = None
    ) -> None:
        """Counts an attempt BEFORE checking it; raises if it does not fit in the window.

        For short codes: simultaneous requests cannot all pass the check before any of them is
        counted, so never more than `max_attempts` guesses are verified. Call `clear` on success.
        """
        await self.ensure_allowed(scope, key, ip_address)
        await self.record_failure(scope, key, ip_address)
        now = self._clock.now()
        window = await self._attempts.window(
            scope, normalize_email(key), ip_address, now - self._window
        )
        if window.count > self._max_attempts:
            raise TooManyLoginAttemptsError(_at_least_one_minute(self._window))

    async def record_failure(self, scope: LoginScope, email: str, ip_address: str | None) -> None:
        now = self._clock.now()
        await self._attempts.record_failure(
            scope,
            normalize_email(email),
            ip_address,
            now,
            purge_before=now - timedelta(hours=LOGIN_ATTEMPT_RETENTION_HOURS),
        )

    async def clear(self, scope: LoginScope, email: str, ip_address: str | None) -> None:
        await self._attempts.clear(scope, normalize_email(email), ip_address)


def _at_least_one_minute(remaining: timedelta) -> timedelta:
    """Whole minutes, rounded up, so the message never promises less than what is left."""
    minutes = max(1, math.ceil(remaining.total_seconds() / 60))
    return timedelta(minutes=minutes)
