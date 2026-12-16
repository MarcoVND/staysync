from dataclasses import dataclass, replace
from decimal import Decimal

from backend.application.extra_charges.duplicate_extra_charge_name import extra_charge_name_taken
from backend.application.extra_charges.extra_charge_field_rules import ExtraChargeFieldRules
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import ConflictError, DuplicateNameError
from backend.domain.extra_charges import ExtraCharge, ExtraChargeValues
from backend.domain.ports import AuditLog, ExtraChargeRepository
from backend.domain.unset import UNSET, Unset

EXTRA_CHARGE_IS_SYSTEM = "extra_charge_is_system"
EXTRA_CHARGE_IS_SYSTEM_MESSAGE = "Los cargos del sistema no se pueden desactivar"


@dataclass(frozen=True, slots=True)
class UpdateExtraChargeCommand:
    """A partial update: a field left as `UNSET` keeps its value."""

    extra_charge_id: int
    actor: AuditActor
    name: str | Unset = UNSET
    suggested_amount: Decimal | Unset = UNSET
    is_active: bool | Unset = UNSET
    ip_address: str | None = None


class UpdateExtraCharge:
    """Edits a charge of the catalog and closes or reopens it (HU-11).

    There is no delete: reservations point at the charges they applied, so the way to retire one is
    `is_active = false`.

    - A system charge (`system_code`) cannot be deactivated: 409 `extra_charge_is_system`. The
      system finds it by its code, never by its name, so it can be renamed and its amount changed.
    - Nothing changes: no write, no audit entry.
    - One audit entry stores only the fields that changed: `extra_charge_deactivated` or
      `extra_charge_reactivated` if the status is the only change, `extra_charge_updated` otherwise.
    """

    def __init__(self, extra_charges: ExtraChargeRepository, audit_log: AuditLog) -> None:
        self._extra_charges = extra_charges
        self._audit_log = audit_log

    async def execute(self, command: UpdateExtraChargeCommand) -> ExtraCharge:
        current = require_found(
            "extra_charge_type", await self._extra_charges.get_by_id(command.extra_charge_id)
        )
        before = current.values()
        target = ExtraChargeFieldRules.validated(self._requested_values(before, command))
        if target == before:
            return current

        if current.is_system and before.is_active and not target.is_active:
            raise ConflictError(EXTRA_CHARGE_IS_SYSTEM, EXTRA_CHARGE_IS_SYSTEM_MESSAGE)
        try:
            updated = await self._extra_charges.update(current.id, target)
        except DuplicateNameError:
            raise extra_charge_name_taken() from None

        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action=self._audit_action(before, target),
                entity_type="extra_charge_type",
                entity_id=current.id,
                old_values=before.as_audited_fields(),
                new_values=target.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return updated

    @staticmethod
    def _requested_values(
        before: ExtraChargeValues, command: UpdateExtraChargeCommand
    ) -> ExtraChargeValues:
        sent = {
            field: getattr(command, field)
            for field in ("name", "suggested_amount", "is_active")
            if not isinstance(getattr(command, field), Unset)
        }
        return replace(before, **sent)

    @staticmethod
    def _audit_action(before: ExtraChargeValues, target: ExtraChargeValues) -> str:
        only_status_changed = replace(before, is_active=target.is_active) == target
        if only_status_changed:
            return "extra_charge_reactivated" if target.is_active else "extra_charge_deactivated"
        return "extra_charge_updated"
