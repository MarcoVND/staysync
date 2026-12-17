from backend.application.shared.require_found import require_found
from backend.domain.payments import Receipt
from backend.domain.ports import PaymentRepository


class GetReceipt:
    """The receipt of a payment; 404 if it does not exist or belongs to another hotel."""

    def __init__(self, payments: PaymentRepository) -> None:
        self._payments = payments

    async def execute(self, payment_id: int) -> Receipt:
        return require_found("receipt", await self._payments.get_receipt(payment_id))
