from backend.application.platform_auth import PLATFORM_USER_ENTITY
from backend.domain.audit import AuditActor, AuditEntry


def mfa_change_entry(
    action: str, actor_id: int, member_id: int, *, enabled: bool, ip_address: str | None
) -> AuditEntry:
    return AuditEntry.of_change(
        actor=AuditActor.platform_member(actor_id),
        action=action,
        entity_type=PLATFORM_USER_ENTITY,
        entity_id=member_id,
        old_values={"mfa_enabled": not enabled},
        new_values={"mfa_enabled": enabled},
        ip_address=ip_address,
    )
