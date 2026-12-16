from backend.domain.emails import NewEmail, format_local_datetime, format_pesos
from backend.domain.enums import EmailType
from backend.domain.payments import (
    PAYMENT_CONCEPT_LABELS,
    PAYMENT_METHOD_LABELS,
    PaymentLine,
    Receipt,
)


def payment_receipt_email(receipt: Receipt, recipient: str, timezone: str) -> NewEmail:
    """The `payment_receipt` email of a payment, with display-ready values: everything the printed receipt shows."""
    return NewEmail(
        email_type=EmailType.PAYMENT_RECEIPT,
        recipient_email=recipient,
        template_data={
            "guest_name": receipt.guest_name,
            "folio": receipt.folio,
            "receipt_number": receipt.receipt_number,
            "hotel_name": receipt.hotel_name,
            "location_name": receipt.location_name,
            "paid_at": format_local_datetime(receipt.issued_at, timezone),
            "payment_concept": PAYMENT_CONCEPT_LABELS[receipt.concept],
            "lines": [_line_row(line) for line in receipt.lines],
            "amount": format_pesos(receipt.total),
            "change": format_pesos(receipt.change_total),
            "remaining_balance": format_pesos(receipt.remaining_balance),
        },
        reservation_id=receipt.reservation_id,
        payment_id=receipt.payment_id,
    )


def _line_row(line: PaymentLine) -> dict[str, str]:
    label = PAYMENT_METHOD_LABELS[line.method]
    if line.reference:
        label = f"{label} ({line.reference})"
    return {"label": label, "value": format_pesos(line.amount)}
