from dataclasses import dataclass

from backend.application.auth.dto import AuthenticatedSession
from backend.application.auth.login_attempt_limiter import LoginAttemptLimiter
from backend.application.sessions import RevokeAllSessions
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.emails import NewEmail, format_local_datetime
from backend.domain.enums import EmailType, LoginScope
from backend.domain.errors import FieldValidationError
from backend.domain.ports import AuditLog, Clock, EmailQueue, PasswordHasher, UserRepository
from backend.domain.users import MIN_PASSWORD_LENGTH

CURRENT_PASSWORD_WRONG_MESSAGE = "La contraseña actual no es correcta"
NEW_PASSWORD_TOO_SHORT_MESSAGE = (
    f"La contraseña debe tener al menos {MIN_PASSWORD_LENGTH} caracteres"
)
NEW_PASSWORD_SAME_MESSAGE = "La nueva contraseña debe ser distinta de la actual"
# Own key, so a wrong "current password" never blocks the real login nor the other way around.
THROTTLE_KEY_PREFIX = "change-password:"


@dataclass(frozen=True, slots=True)
class ChangePasswordCommand:
    authenticated: AuthenticatedSession
    current_password: str
    new_password: str
    ip_address: str | None = None


class ChangePassword:
    """A signed-in user changes their own password (HU-44).

    A wrong current password counts as a failed attempt of the login limiter (scope hotel, key
    `change-password:<user id>` plus IP: 5 per 15 minutes); once the limit is reached the password
    is not even checked. The failure is saved by the limiter in its own transaction, so it stays
    although the request rolls back.

    On success, in the transaction of the request: the new hash, every other session closed (the
    one in use stays open), the `password_changed` email in the queue and the audit entry.
    """

    def __init__(
        self,
        users: UserRepository,
        revoke_all_sessions: RevokeAllSessions,
        email_queue: EmailQueue,
        audit_log: AuditLog,
        password_hasher: PasswordHasher,
        limiter: LoginAttemptLimiter,
        clock: Clock,
    ) -> None:
        self._users = users
        self._revoke_all_sessions = revoke_all_sessions
        self._email_queue = email_queue
        self._audit_log = audit_log
        self._password_hasher = password_hasher
        self._limiter = limiter
        self._clock = clock

    async def execute(self, command: ChangePasswordCommand) -> None:
        user = command.authenticated.user
        throttle_key = f"{THROTTLE_KEY_PREFIX}{user.id}"
        await self._limiter.ensure_allowed(LoginScope.HOTEL, throttle_key, command.ip_address)

        if user.password_hash is None or not self._password_hasher.verify(
            command.current_password, user.password_hash
        ):
            await self._limiter.record_failure(LoginScope.HOTEL, throttle_key, command.ip_address)
            raise FieldValidationError("current_password", CURRENT_PASSWORD_WRONG_MESSAGE)
        if len(command.new_password) < MIN_PASSWORD_LENGTH:
            raise FieldValidationError("new_password", NEW_PASSWORD_TOO_SHORT_MESSAGE)
        if command.new_password == command.current_password:
            raise FieldValidationError("new_password", NEW_PASSWORD_SAME_MESSAGE)

        now = self._clock.now()
        await self._users.set_password_hash(
            user.id, self._password_hasher.hash(command.new_password)
        )
        closed_sessions = await self._revoke_all_sessions.execute(
            user.id, except_session_id=command.authenticated.session.id
        )
        await self._email_queue.enqueue(
            NewEmail(
                email_type=EmailType.PASSWORD_CHANGED,
                recipient_email=user.email,
                template_data={
                    "full_name": user.full_name,
                    "changed_at": format_local_datetime(now, command.authenticated.hotel.timezone),
                },
                user_id=user.id,
            )
        )
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.hotel_user(user.id),
                action="password_changed",
                entity_type="user",
                entity_id=user.id,
                new_values={"other_sessions_closed": closed_sessions},
                ip_address=command.ip_address,
            )
        )
        await self._limiter.clear(LoginScope.HOTEL, throttle_key, command.ip_address)
