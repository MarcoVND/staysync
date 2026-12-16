from decimal import Decimal

from backend.domain.emails import NewEmail, format_local_datetime
from backend.domain.enums import EmailType
from backend.domain.payments import PAYMENT_CONCEPT_LABELS, Receipt


def format_pesos(amount: Decimal) -> str:
    return f"${amount:,.2f}"


def payment_receipt_email(receipt: Receipt, recipient: str, timezone: str) -> NewEmail:
    """The `payment_receipt` email of a payment, with display-ready values."""
    return NewEmail(
        email_type=EmailType.PAYMENT_RECEIPT,
        recipient_email=recipient,
        template_data={
            "guest_name": receipt.guest_name,
            "folio": receipt.folio,
            "amount": format_pesos(receipt.total),
            "payment_concept": PAYMENT_CONCEPT_LABELS[receipt.concept],
            "payment_method": receipt.methods_label,
            "paid_at": format_local_datetime(receipt.issued_at, timezone),
        },
        reservation_id=receipt.reservation_id,
        payment_id=receipt.payment_id,
    )
