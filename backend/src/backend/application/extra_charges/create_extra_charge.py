from dataclasses import dataclass
from decimal import Decimal

from backend.application.extra_charges.duplicate_extra_charge_name import extra_charge_name_taken
from backend.application.extra_charges.extra_charge_field_rules import ExtraChargeFieldRules
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.errors import DuplicateNameError
from backend.domain.extra_charges import ExtraCharge, ExtraChargeValues
from backend.domain.ports import AuditLog, ExtraChargeRepository


@dataclass(frozen=True, slots=True)
class CreateExtraChargeCommand:
    name: str
    suggested_amount: Decimal
    actor: AuditActor
    ip_address: str | None = None


class CreateExtraCharge:
    """Adds a charge to the catalog of the hotel (HU-11), active and without `system_code`.

    The name is unique within the hotel without regard to letter case: the unique index decides,
    so two simultaneous requests cannot both win. The audit entry `extra_charge_created` is saved
    with it.
    """

    def __init__(self, extra_charges: ExtraChargeRepository, audit_log: AuditLog) -> None:
        self._extra_charges = extra_charges
        self._audit_log = audit_log

    async def execute(self, command: CreateExtraChargeCommand) -> ExtraCharge:
        values = ExtraChargeFieldRules.validated(
            ExtraChargeValues(name=command.name, suggested_amount=command.suggested_amount)
        )
        try:
            charge = await self._extra_charges.add(values)
        except DuplicateNameError:
            raise extra_charge_name_taken() from None
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="extra_charge_created",
                entity_type="extra_charge_type",
                entity_id=charge.id,
                new_values=values.as_audited_fields(),
                ip_address=command.ip_address,
            )
        )
        return charge
