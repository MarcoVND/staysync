from dataclasses import dataclass

from backend.application.passwords.resolve_auth_token import AuthTokenResolver
from backend.application.sessions import RevokeAllSessions
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.emails import NewEmail, format_local_datetime
from backend.domain.enums import AuthTokenPurpose, EmailType
from backend.domain.errors import ExpiredAuthTokenError, FieldValidationError
from backend.domain.ports import (
    AuditLog,
    AuthTokenRepository,
    Clock,
    EmailQueue,
    PasswordHasher,
    UserRepository,
)
from backend.domain.users import MIN_PASSWORD_LENGTH

PASSWORD_TOO_SHORT_MESSAGE = f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres"
AUDIT_ACTION_BY_PURPOSE = {
    AuthTokenPurpose.PASSWORD_RESET: "password_reset",
    AuthTokenPurpose.ACCOUNT_SETUP: "account_activated",
}


@dataclass(frozen=True, slots=True)
class ResetPasswordCommand:
    token: str
    password: str
    ip_address: str | None = None


class ResetPassword:
    """Sets the password with a link of either purpose: recovery or activation of a new account.

    Everything runs in the transaction of the request: the new password, the used link (and any
    other unused one of the user), the closed sessions, the email in the queue and the audit entry
    are saved together or none is.
    """

    def __init__(
        self,
        resolver: AuthTokenResolver,
        users: UserRepository,
        tokens: AuthTokenRepository,
        revoke_all_sessions: RevokeAllSessions,
        email_queue: EmailQueue,
        audit_log: AuditLog,
        password_hasher: PasswordHasher,
        clock: Clock,
    ) -> None:
        self._resolver = resolver
        self._users = users
        self._tokens = tokens
        self._revoke_all_sessions = revoke_all_sessions
        self._email_queue = email_queue
        self._audit_log = audit_log
        self._password_hasher = password_hasher
        self._clock = clock

    async def execute(self, command: ResetPasswordCommand) -> None:
        resolved = await self._resolver.resolve(command.token)
        if len(command.password) < MIN_PASSWORD_LENGTH:
            raise FieldValidationError("password", PASSWORD_TOO_SHORT_MESSAGE)
        user, token = resolved.user, resolved.token

        now = self._clock.now()
        # Atomic: of two simultaneous requests with the same link, only one gets to use it.
        if not await self._tokens.mark_as_used(token.id, now):
            raise ExpiredAuthTokenError
        for purpose in AuthTokenPurpose:
            await self._tokens.mark_unused_as_used(user.id, purpose, now)

        await self._users.set_password_hash(user.id, self._password_hasher.hash(command.password))
        await self._revoke_all_sessions.execute(user.id)
        await self._email_queue.enqueue(
            NewEmail(
                email_type=EmailType.PASSWORD_CHANGED,
                recipient_email=user.email,
                template_data={
                    "full_name": user.full_name,
                    "changed_at": format_local_datetime(now, resolved.hotel.timezone),
                },
                user_id=user.id,
            )
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(user.id),
                action=AUDIT_ACTION_BY_PURPOSE[token.purpose],
                entity_type="user",
                entity_id=user.id,
                new_values={"link_purpose": token.purpose.value},
                ip_address=command.ip_address,
            )
        )
