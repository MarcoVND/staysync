from dataclasses import dataclass
from datetime import timedelta

from backend.application.auth import LoginAttemptLimiter
from backend.application.platform_auth.dto import (
    MfaCodeRequired,
    MfaSetupRequired,
    PlatformLoginResult,
    RequestOrigin,
)
from backend.application.platform_auth.open_platform_session import PlatformSessionOpener
from backend.domain.enums import LoginScope
from backend.domain.errors import InvalidCredentialsError
from backend.domain.platform_users import PlatformUser
from backend.domain.ports import Clock, PasswordHasher, PlatformUserRepository, TokenService
from backend.domain.tokens import (
    MFA_CHALLENGE_LIFETIME,
    MFA_SETUP_LIFETIME,
    NO_SESSION_ID,
    TokenType,
)
from backend.domain.users import normalize_email


@dataclass(frozen=True, slots=True)
class PlatformLoginCommand:
    email: str
    password: str
    origin: RequestOrigin


class LoginPlatformUser:
    """First step of the panel login. Opens a session only if no second factor is needed."""

    def __init__(
        self,
        users: PlatformUserRepository,
        session_opener: PlatformSessionOpener,
        token_service: TokenService,
        password_hasher: PasswordHasher,
        limiter: LoginAttemptLimiter,
        clock: Clock,
        dummy_password_hash: str,
    ) -> None:
        self._users = users
        self._session_opener = session_opener
        self._token_service = token_service
        self._password_hasher = password_hasher
        self._limiter = limiter
        self._clock = clock
        # Verified when the email is unknown so the response time does not reveal it.
        self._dummy_password_hash = dummy_password_hash

    async def execute(self, command: PlatformLoginCommand) -> PlatformLoginResult:
        email, ip_address = normalize_email(command.email), command.origin.ip_address
        await self._limiter.ensure_allowed(LoginScope.PLATFORM, email, ip_address)

        user = await self._users.get_by_email(email)
        stored_hash = user.password_hash if user is not None else None
        password_is_valid = self._password_hasher.verify(
            command.password, stored_hash or self._dummy_password_hash
        )
        if user is None or stored_hash is None or not password_is_valid or not user.is_active:
            await self._limiter.record_failure(LoginScope.PLATFORM, email, ip_address)
            raise InvalidCredentialsError
        await self._limiter.clear(LoginScope.PLATFORM, email, ip_address)

        if user.mfa_enabled:
            token = self._issue(TokenType.PLATFORM_MFA_CHALLENGE, user, MFA_CHALLENGE_LIFETIME)
            return MfaCodeRequired(token, int(MFA_CHALLENGE_LIFETIME.total_seconds()))
        if user.must_set_up_mfa:
            token = self._issue(TokenType.PLATFORM_MFA_SETUP, user, MFA_SETUP_LIFETIME)
            return MfaSetupRequired(token, int(MFA_SETUP_LIFETIME.total_seconds()))
        return await self._session_opener.open(user, command.origin)

    def _issue(self, token_type: TokenType, user: PlatformUser, lifetime: timedelta) -> str:
        return self._token_service.issue(
            token_type,
            user_id=user.id,
            session_id=NO_SESSION_ID,
            role=user.role.value,
            hotel_id=None,
            issued_at=self._clock.now(),
            lifetime=lifetime,
        ).value
