from backend.application.shared.money_rules import validated_money
from backend.domain.errors import FieldValidationError
from backend.domain.extra_charges import MAX_EXTRA_CHARGE_NAME_LENGTH, ExtraChargeValues

NAME_REQUIRED_MESSAGE = "Escribe el nombre del cargo"
NAME_TOO_LONG_MESSAGE = f"El nombre no puede tener más de {MAX_EXTRA_CHARGE_NAME_LENGTH} caracteres"
AMOUNT_NEGATIVE_MESSAGE = "El monto sugerido no puede ser negativo"


class ExtraChargeFieldRules:
    """The rules of the fields of a charge of the catalog: the same when it is created and when it is edited (HU-11).

    `validated` returns the values ready to store: trimmed name and an amount with exactly two decimals.
    """

    @staticmethod
    def validated(values: ExtraChargeValues) -> ExtraChargeValues:
        name = values.name.strip()
        if not name:
            raise FieldValidationError("name", NAME_REQUIRED_MESSAGE)
        if len(name) > MAX_EXTRA_CHARGE_NAME_LENGTH:
            raise FieldValidationError("name", NAME_TOO_LONG_MESSAGE)
        return ExtraChargeValues(
            name=name,
            suggested_amount=validated_money(
                "suggested_amount", values.suggested_amount, AMOUNT_NEGATIVE_MESSAGE
            ),
            is_active=values.is_active,
        )
