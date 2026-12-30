from backend.application.platform_auth.dto import PlatformSessionResult, RequestOrigin
from backend.application.platform_auth.mfa_code_verifier import MfaCodeVerifier
from backend.application.platform_auth.open_platform_session import PlatformSessionOpener
from backend.domain.errors import InvalidSessionError
from backend.domain.ports import PlatformUserRepository, TokenService
from backend.domain.tokens import TokenType


class VerifyLoginCode:
    """Second step of the panel login: the temporary token of the first one plus the 6-digit code."""

    def __init__(
        self,
        users: PlatformUserRepository,
        token_service: TokenService,
        verifier: MfaCodeVerifier,
        session_opener: PlatformSessionOpener,
    ) -> None:
        self._users = users
        self._token_service = token_service
        self._verifier = verifier
        self._session_opener = session_opener

    async def execute(
        self, mfa_token: str, code: str, origin: RequestOrigin
    ) -> PlatformSessionResult:
        claims = self._token_service.decode(mfa_token, TokenType.PLATFORM_MFA_CHALLENGE)
        user = await self._users.get_by_id(claims.user_id)
        if user is None or not user.is_active or not user.mfa_enabled:
            raise InvalidSessionError
        await self._verifier.reserve_attempt(user)
        await self._verifier.verify(user, code)
        await self._verifier.forget_attempts(user)
        return await self._session_opener.open(user, origin)
