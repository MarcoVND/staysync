from collections.abc import Sequence
from decimal import Decimal

from backend.domain.enums import PaymentMethod
from backend.domain.errors import FieldValidationError
from backend.domain.payments.payment import PaymentLine
from backend.domain.room_types import MAX_MONEY, MONEY_STEP

MAX_LINES = 10
MAX_REFERENCE_LENGTH = 60  # column `payment_lines.reference`
LINES_REQUIRED_MESSAGE = "Agrega al menos una forma de pago"
TOO_MANY_LINES_MESSAGE = f"Usa máximo {MAX_LINES} formas de pago"
AMOUNT_POSITIVE_MESSAGE = "El monto debe ser mayor a 0"
AMOUNT_DECIMALS_MESSAGE = "Usa máximo 2 decimales"
AMOUNT_TOO_LARGE_MESSAGE = "El monto es demasiado grande"
REFERENCE_REQUIRED_MESSAGE = "Captura la referencia"
REFERENCE_TOO_LONG_MESSAGE = f"La referencia admite máximo {MAX_REFERENCE_LENGTH} caracteres"
RECEIVED_TOO_LOW_MESSAGE = "Lo recibido no puede ser menor al monto"


def _money(field: str, amount: Decimal, minimum_message: str) -> Decimal:
    if not amount.is_finite():
        raise FieldValidationError(field, AMOUNT_DECIMALS_MESSAGE)
    if amount <= 0:
        raise FieldValidationError(field, minimum_message)
    cents = amount.quantize(MONEY_STEP)
    if cents != amount:
        raise FieldValidationError(field, AMOUNT_DECIMALS_MESSAGE)
    if cents > MAX_MONEY:
        raise FieldValidationError(field, AMOUNT_TOO_LARGE_MESSAGE)
    return cents


def validated_payment_lines(lines: Sequence[PaymentLine]) -> tuple[PaymentLine, ...]:
    """The lines of a payment ready to store (RF-31, RF-32); errors name `lines.<index>.<field>`.

    - at least one line, each with an amount above 0 and at most two decimals;
    - transfer and terminal need a reference; cash never keeps one;
    - cash records what the guest handed over (it defaults to the amount, no change) and it
      cannot be less than the amount; the other methods never have a received amount.
    """
    if not lines:
        raise FieldValidationError("lines", LINES_REQUIRED_MESSAGE)
    if len(lines) > MAX_LINES:
        raise FieldValidationError("lines", TOO_MANY_LINES_MESSAGE)
    return tuple(_validated_line(index, line) for index, line in enumerate(lines))


def _validated_line(index: int, line: PaymentLine) -> PaymentLine:
    prefix = f"lines.{index}"
    amount = _money(f"{prefix}.amount", line.amount, AMOUNT_POSITIVE_MESSAGE)
    if line.method is PaymentMethod.CASH:
        received = (
            amount
            if line.amount_received is None
            else _money(f"{prefix}.amount_received", line.amount_received, AMOUNT_POSITIVE_MESSAGE)
        )
        if received < amount:
            raise FieldValidationError(f"{prefix}.amount_received", RECEIVED_TOO_LOW_MESSAGE)
        return PaymentLine(PaymentMethod.CASH, amount, received, None)
    reference = (line.reference or "").strip()
    if not reference:
        raise FieldValidationError(f"{prefix}.reference", REFERENCE_REQUIRED_MESSAGE)
    if len(reference) > MAX_REFERENCE_LENGTH:
        raise FieldValidationError(f"{prefix}.reference", REFERENCE_TOO_LONG_MESSAGE)
    return PaymentLine(line.method, amount, None, reference)
