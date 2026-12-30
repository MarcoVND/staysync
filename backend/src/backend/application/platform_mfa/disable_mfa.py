from backend.application.platform_auth import MfaCodeVerifier
from backend.application.platform_mfa.mfa_audit import mfa_change_entry
from backend.domain.errors import ConflictError, FieldValidationError
from backend.domain.platform_users import PlatformUser
from backend.domain.ports import PasswordHasher, PlatformAuditLog, PlatformUserRepository

WRONG_PASSWORD_MESSAGE = "La contraseña no es correcta"


class DisableMfa:
    """Turns the member's own second factor off, with their password and a current code."""

    def __init__(
        self,
        users: PlatformUserRepository,
        verifier: MfaCodeVerifier,
        password_hasher: PasswordHasher,
        audit_log: PlatformAuditLog,
    ) -> None:
        self._users = users
        self._verifier = verifier
        self._password_hasher = password_hasher
        self._audit_log = audit_log

    async def execute(
        self, user: PlatformUser, password: str, code: str, ip_address: str | None
    ) -> None:
        if user.requires_mfa:
            raise ConflictError(
                "mfa_required", "El segundo factor es obligatorio para un super admin"
            )
        if not user.mfa_enabled:
            raise ConflictError("mfa_not_enabled", "Tu segundo factor no está activo")

        # Wrong passwords count too: an open session must not be a way to guess them.
        await self._verifier.reserve_attempt(user)
        if user.password_hash is None or not self._password_hasher.verify(
            password, user.password_hash
        ):
            raise FieldValidationError("password", WRONG_PASSWORD_MESSAGE)
        await self._verifier.verify(user, code)
        await self._verifier.forget_attempts(user)

        await self._users.disable_mfa(user.id)
        await self._audit_log.record(
            mfa_change_entry("mfa_disabled", user.id, user.id, enabled=False, ip_address=ip_address)
        )
