from dataclasses import dataclass

from backend.application.platform_auth import PLATFORM_USER_ENTITY
from backend.application.sessions import RevokeAllSessions
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.enums import AuthTokenPurpose
from backend.domain.errors import (
    ExpiredAuthTokenError,
    FieldValidationError,
    InvalidAuthTokenError,
)
from backend.domain.platform_users import PlatformUser
from backend.domain.ports import (
    Clock,
    PasswordHasher,
    PlatformAuditLog,
    PlatformAuthTokenRepository,
    PlatformUserRepository,
    TokenHasher,
)
from backend.domain.tokens import AuthToken
from backend.domain.users import MIN_PASSWORD_LENGTH

PASSWORD_TOO_SHORT_MESSAGE = f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres"
AUDIT_ACTION_BY_PURPOSE = {
    AuthTokenPurpose.PASSWORD_RESET: "password_reset",
    AuthTokenPurpose.ACCOUNT_SETUP: "account_activated",
}


@dataclass(frozen=True, slots=True)
class PlatformAuthTokenSummary:
    token: AuthToken
    user: PlatformUser


class PlatformAuthTokenResolver:
    """Opens a link of the StaySync team. Used, expired or of a deactivated member: same answer."""

    def __init__(
        self,
        tokens: PlatformAuthTokenRepository,
        users: PlatformUserRepository,
        token_hasher: TokenHasher,
        clock: Clock,
    ) -> None:
        self._tokens = tokens
        self._users = users
        self._token_hasher = token_hasher
        self._clock = clock

    async def resolve(self, raw_token: str) -> PlatformAuthTokenSummary:
        token = await self._tokens.get_by_hash(self._token_hasher.hash(raw_token))
        user = await self._users.get_by_id(token.user_id) if token is not None else None
        if token is None or user is None:
            raise InvalidAuthTokenError
        if not token.is_usable_at(self._clock.now()) or not user.is_active:
            raise ExpiredAuthTokenError
        return PlatformAuthTokenSummary(token, user)


class SetPlatformPassword:
    """Defines the password with a link of either purpose. The second factor is never touched."""

    def __init__(
        self,
        resolver: PlatformAuthTokenResolver,
        users: PlatformUserRepository,
        tokens: PlatformAuthTokenRepository,
        revoke_all_sessions: RevokeAllSessions,
        audit_log: PlatformAuditLog,
        password_hasher: PasswordHasher,
        clock: Clock,
    ) -> None:
        self._resolver = resolver
        self._users = users
        self._tokens = tokens
        self._revoke_all_sessions = revoke_all_sessions
        self._audit_log = audit_log
        self._password_hasher = password_hasher
        self._clock = clock

    async def execute(self, raw_token: str, password: str, ip_address: str | None) -> None:
        resolved = await self._resolver.resolve(raw_token)
        if len(password) < MIN_PASSWORD_LENGTH:
            raise FieldValidationError("password", PASSWORD_TOO_SHORT_MESSAGE)
        user, token = resolved.user, resolved.token

        now = self._clock.now()
        # Atomic: of two simultaneous requests with the same link, only one gets to use it.
        if not await self._tokens.mark_as_used(token.id, now):
            raise ExpiredAuthTokenError
        await self._tokens.mark_all_unused_as_used(user.id, now)
        await self._users.set_password_hash(user.id, self._password_hasher.hash(password))
        await self._revoke_all_sessions.execute(user.id)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.platform_member(user.id),
                action=AUDIT_ACTION_BY_PURPOSE[token.purpose],
                entity_type=PLATFORM_USER_ENTITY,
                entity_id=user.id,
                new_values={"link_purpose": token.purpose.value},
                ip_address=ip_address,
            )
        )
