from dataclasses import dataclass
from decimal import Decimal

from backend.application.cash.cash_shift_detail_loader import CashShiftDetailLoader
from backend.application.shared.money_rules import validated_money
from backend.application.shared.require_found import require_found
from backend.domain.audit import AuditActor, AuditEntry
from backend.domain.cash import CashShiftDetail, cash_difference
from backend.domain.ports import AuditLog, CashShiftReader, CashShiftRepository, Clock

NEGATIVE_COUNTED_CASH_MESSAGE = "El efectivo contado no puede ser negativo"


@dataclass(frozen=True, slots=True)
class CloseCashShiftCommand:
    shift_id: int
    user_id: int
    counted_cash: Decimal
    actor: AuditActor
    notes: str | None = None
    ip_address: str | None = None


class CloseCashShift:
    """Makes the cash cut: saves the counted cash and closes the shift (HU-23, RF-35).

    - Only the owner closes it (403), and only once (409), even if they are a manager.
    - The counted cash is not negative and has at most two decimals (422 next to `counted_cash`).
    - The shift is locked: a payment in progress finishes first or finds the shift closed, so the
      summary the cashier sees is the final one.
    - The audit entry `cash_shift_closed` carries the expected cash and the difference.
    - It answers the shift with its final summary and payments.
    """

    def __init__(
        self,
        shifts: CashShiftRepository,
        reader: CashShiftReader,
        loader: CashShiftDetailLoader,
        audit_log: AuditLog,
        clock: Clock,
    ) -> None:
        self._shifts = shifts
        self._reader = reader
        self._loader = loader
        self._audit_log = audit_log
        self._clock = clock

    async def execute(self, command: CloseCashShiftCommand) -> CashShiftDetail:
        shift = require_found("cash_shift", await self._shifts.lock_by_id(command.shift_id))
        shift.ensure_can_be_closed_by(command.user_id)
        counted_cash = validated_money(
            "counted_cash", command.counted_cash, NEGATIVE_COUNTED_CASH_MESSAGE
        )
        notes = (command.notes or "").strip() or None
        before = require_found("cash_shift", await self._reader.get_summary(shift.id))

        await self._shifts.close(shift.id, counted_cash, notes, self._clock.now())
        await self._audit_log.record(
            AuditEntry.of_change(
                actor=command.actor,
                action="cash_shift_closed",
                entity_type="cash_shift",
                entity_id=shift.id,
                old_values={"closed_at": None},
                new_values={
                    "counted_cash": counted_cash,
                    "expected_cash": before.expected_cash,
                    "cash_difference": cash_difference(counted_cash, before.expected_cash),
                    "cash_total": before.cash_total,
                    "transfer_total": before.transfer_total,
                    "terminal_total": before.terminal_total,
                    "notes": notes,
                },
                ip_address=command.ip_address,
            )
        )
        closed = require_found("cash_shift", await self._shifts.get_by_id(shift.id))
        return await self._loader.load(closed)
