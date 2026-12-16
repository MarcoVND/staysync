from decimal import Decimal

from backend.domain.errors import FieldValidationError
from backend.domain.room_types import MAX_MONEY, MONEY_STEP

MONEY_DECIMALS_MESSAGE = "Usa máximo 2 decimales"
MONEY_TOO_LARGE_MESSAGE = "El monto es demasiado grande"


def validated_money(field: str, amount: Decimal, negative_message: str) -> Decimal:
    """An amount of pesos ready to store: not negative, at most two decimals, within the column.

    It returns the amount with exactly two decimals, so «800» and «800.00» are the same value
    everywhere (comparison, database and audit log). `field` is where the 422 message appears.
    """
    if not amount.is_finite():
        raise FieldValidationError(field, MONEY_DECIMALS_MESSAGE)
    if amount < 0:
        raise FieldValidationError(field, negative_message)
    cents = amount.quantize(MONEY_STEP)
    if cents != amount:
        raise FieldValidationError(field, MONEY_DECIMALS_MESSAGE)
    if cents > MAX_MONEY:
        raise FieldValidationError(field, MONEY_TOO_LARGE_MESSAGE)
    return cents
