from collections.abc import Mapping
from dataclasses import dataclass

from backend.domain.audit.actor import AuditActor
from backend.domain.audit.change_set import JsonValue, compute_change_set


@dataclass(frozen=True, slots=True)
class AuditEntry:
    """One audited operation. `old_values` and `new_values` come from `compute_change_set`.

    Actions: `create`, `update`, `deactivate`, `status_change`, `status_rollback`, `support_access`...
    """

    actor: AuditActor
    action: str
    entity_type: str
    entity_id: int | None
    old_values: dict[str, JsonValue] | None = None
    new_values: dict[str, JsonValue] | None = None
    ip_address: str | None = None

    @classmethod
    def of_change(
        cls,
        *,
        actor: AuditActor,
        action: str,
        entity_type: str,
        entity_id: int | None,
        old_values: Mapping[str, object] | None = None,
        new_values: Mapping[str, object] | None = None,
        ip_address: str | None = None,
    ) -> AuditEntry:
        """Build an entry from the raw before/after state: keeps changed fields only, redacted."""
        change_set = compute_change_set(old_values, new_values)
        return cls(
            actor=actor,
            action=action,
            entity_type=entity_type,
            entity_id=entity_id,
            old_values=change_set.old_values,
            new_values=change_set.new_values,
            ip_address=ip_address,
        )
