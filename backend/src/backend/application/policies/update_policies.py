from dataclasses import dataclass

from backend.application.policies.policy_field_rules import PolicyFieldRules
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.policies import HotelPolicies, PolicyValues
from backend.domain.ports import AuditLog, HotelPoliciesRepository


@dataclass(frozen=True, slots=True)
class UpdatePoliciesCommand:
    values: PolicyValues
    actor: AuditActor
    ip_address: str | None = None


class UpdatePolicies:
    """Replaces the policies of the hotel (HU-11): `PUT`, so every value is sent.

    - They apply to reservations created from now on; each reservation keeps its own deposit
      percentage, so none that exists changes.
    - Nothing changes: no write, no audit entry, and «último cambio» stays as it was.
    - Otherwise the user is saved as `updated_by` and one audit entry `policies_updated` stores
      only the fields that changed. The time zone is read from the same row on every request, so
      `/api/auth/me` reports the new one right away.
    """

    def __init__(self, policies: HotelPoliciesRepository, audit_log: AuditLog) -> None:
        self._policies = policies
        self._audit_log = audit_log

    async def execute(self, command: UpdatePoliciesCommand) -> HotelPolicies:
        current = require_found("policies", await self._policies.get())
        target = PolicyFieldRules.validated(command.values)
        if target == current.values:
            return current

        updated = await self._policies.save(target, updated_by=command.actor.user_id)
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="policies_updated",
                entity_type="hotel_settings",
                entity_id=current.hotel_id,
                old_values=current.values.as_audited_fields(),
                new_values=target.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return updated
