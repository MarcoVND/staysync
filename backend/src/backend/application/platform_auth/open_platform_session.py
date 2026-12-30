from backend.application.platform_auth.dto import PlatformSessionResult, RequestOrigin
from backend.application.sessions import SessionLifecycle
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.platform_users import PlatformUser
from backend.domain.ports import Clock, PlatformAuditLog, PlatformUserRepository

PLATFORM_USER_ENTITY = "platform_user"
LOGIN_ACTION = "login"


class PlatformSessionOpener:
    """Last step of every login of the panel: opens the session and records it in the audit log.

    The caller has already verified everything the member must prove (password and second factor).
    """

    def __init__(
        self,
        users: PlatformUserRepository,
        lifecycle: SessionLifecycle,
        audit_log: PlatformAuditLog,
        clock: Clock,
    ) -> None:
        self._users = users
        self._lifecycle = lifecycle
        self._audit_log = audit_log
        self._clock = clock

    async def open(self, user: PlatformUser, origin: RequestOrigin) -> PlatformSessionResult:
        opened = await self._lifecycle.open(
            owner_id=user.id,
            role=user.role.value,
            hotel_id=None,
            user_agent=origin.user_agent,
            ip_address=origin.ip_address,
        )
        await self._users.update_last_login(user.id, self._clock.now())
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=AuditActor.platform_member(user.id),
                action=LOGIN_ACTION,
                entity_type=PLATFORM_USER_ENTITY,
                entity_id=user.id,
                new_values={"mfa_used": user.mfa_enabled},
                ip_address=origin.ip_address,
            )
        )
        return PlatformSessionResult(opened.tokens, user, self._lifecycle.policy.idle_timeout)
