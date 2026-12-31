from dataclasses import dataclass, replace

from backend.application.platform_auth import (
    AuthenticatePlatformSession,
    MfaCodeVerifier,
    PlatformSessionOpener,
    PlatformSessionResult,
    RequestOrigin,
)
from backend.application.platform_mfa.mfa_audit import mfa_change_entry
from backend.domain.errors import ConflictError, InvalidSessionError
from backend.domain.platform_users import PlatformUser
from backend.domain.ports import (
    PlatformAuditLog,
    PlatformUserRepository,
    SecretCipher,
    TokenService,
    TotpService,
)
from backend.domain.tokens import TokenType


def _already_enabled() -> ConflictError:
    return ConflictError("mfa_already_enabled", "Tu segundo factor ya está activo")


@dataclass(frozen=True, slots=True)
class MfaSetupSubject:
    """Who is setting the factor up: a signed-in member, or a super admin halfway through the login."""

    user: PlatformUser
    has_session: bool


class MfaSetupAuthenticator:
    """Accepts a session of the panel or the setup token that the login gives to a super admin."""

    def __init__(
        self,
        users: PlatformUserRepository,
        token_service: TokenService,
        authenticate_session: AuthenticatePlatformSession,
    ) -> None:
        self._users = users
        self._token_service = token_service
        self._authenticate_session = authenticate_session

    async def execute(self, token: str) -> MfaSetupSubject:
        try:
            claims = self._token_service.decode(token, TokenType.PLATFORM_MFA_SETUP)
        except InvalidSessionError:
            authenticated = await self._authenticate_session.execute(token)
            return MfaSetupSubject(authenticated.user, has_session=True)
        user = await self._users.get_by_id(claims.user_id)
        # Once the factor is on, the setup token is worth nothing: the login must ask for a code.
        if user is None or not user.is_active or user.mfa_enabled:
            raise InvalidSessionError
        return MfaSetupSubject(user, has_session=False)


@dataclass(frozen=True, slots=True)
class MfaSetup:
    secret: str
    otpauth_uri: str


class StartMfaSetup:
    """Creates a secret that does nothing until `ActivateMfa` proves the app has it.

    Each call replaces the unfinished setup: a secret shown earlier can never be activated later.
    """

    def __init__(
        self, users: PlatformUserRepository, totp: TotpService, cipher: SecretCipher
    ) -> None:
        self._users = users
        self._totp = totp
        self._cipher = cipher

    async def execute(self, user: PlatformUser) -> MfaSetup:
        secret = self._totp.generate_secret()
        if not await self._users.store_pending_totp_secret(user.id, self._cipher.encrypt(secret)):
            raise _already_enabled()
        return MfaSetup(secret, self._totp.provisioning_uri(secret, user.email))


class ActivateMfa:
    """Turns the second factor on with a valid code and, during the login, opens the session."""

    def __init__(
        self,
        users: PlatformUserRepository,
        verifier: MfaCodeVerifier,
        session_opener: PlatformSessionOpener,
        audit_log: PlatformAuditLog,
    ) -> None:
        self._users = users
        self._verifier = verifier
        self._session_opener = session_opener
        self._audit_log = audit_log

    async def execute(
        self, subject: MfaSetupSubject, code: str, origin: RequestOrigin
    ) -> PlatformSessionResult | None:
        """The new session, or None if the member already had one."""
        user = subject.user
        if user.mfa_enabled:
            raise _already_enabled()
        if user.encrypted_totp_secret is None:
            raise ConflictError("mfa_setup_not_started", "Genera primero el código QR")

        await self._verifier.reserve_attempt(user)
        timecode = self._verifier.timecode_of(user, code)
        if not await self._users.enable_mfa(user.id, user.encrypted_totp_secret, timecode):
            raise ConflictError(
                "mfa_setup_replaced", "El código QR cambió. Escanéalo de nuevo para continuar"
            )
        await self._verifier.forget_attempts(user)
        await self._audit_log.record(
            mfa_change_entry(
                "mfa_enabled", user.id, user.id, enabled=True, ip_address=origin.ip_address
            )
        )
        if subject.has_session:
            return None
        return await self._session_opener.open(replace(user, mfa_enabled=True), origin)
