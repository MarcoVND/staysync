from backend.application.platform_auth.dto import (
    AuthenticatedPlatformSession,
    PlatformSessionResult,
)
from backend.application.sessions import SessionLifecycle
from backend.domain.errors import InvalidSessionError
from backend.domain.platform_users import PlatformUser
from backend.domain.ports import PlatformUserRepository


def _usable(user: PlatformUser | None) -> PlatformUser:
    """A super admin whose second factor is off cannot keep working, even with an open session."""
    if user is None or not user.is_active or user.must_set_up_mfa:
        raise InvalidSessionError
    return user


class AuthenticatePlatformSession:
    """Runs on every request of the panel: the session and the member must still be usable."""

    def __init__(self, users: PlatformUserRepository, lifecycle: SessionLifecycle) -> None:
        self._users = users
        self._lifecycle = lifecycle

    async def execute(self, access_token: str) -> AuthenticatedPlatformSession:
        claims = self._lifecycle.decode_access_token(access_token)
        session = await self._lifecycle.load_for_access(claims)
        user = _usable(await self._users.get_by_id(session.owner_id))
        await self._lifecycle.record_activity(session)
        return AuthenticatedPlatformSession(user=user, session=session)


class RefreshPlatformSession:
    """Exchanges the current refresh token for new tokens; the old refresh token stops working."""

    def __init__(self, users: PlatformUserRepository, lifecycle: SessionLifecycle) -> None:
        self._users = users
        self._lifecycle = lifecycle

    async def execute(self, refresh_token: str) -> PlatformSessionResult:
        claims = self._lifecycle.decode_refresh_token(refresh_token)
        session = await self._lifecycle.load_for_refresh(claims, refresh_token)
        user = _usable(await self._users.get_by_id(session.owner_id))
        tokens = await self._lifecycle.rotate(session, user.role.value, hotel_id=None)
        return PlatformSessionResult(tokens, user, self._lifecycle.policy.idle_timeout)
