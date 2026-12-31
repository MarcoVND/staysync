from decimal import Decimal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from backend.domain.errors import FieldValidationError
from backend.domain.policies import (
    MAX_DEPOSIT_PERCENTAGE,
    MAX_HOLD_HOURS,
    MAX_RESCHEDULE_VALIDITY,
    MAX_TIMEZONE_LENGTH,
    MIN_DEPOSIT_PERCENTAGE,
    PERCENTAGE_STEP,
    PolicyValues,
)

DEPOSIT_RANGE_MESSAGE = (
    f"El anticipo debe estar entre {MIN_DEPOSIT_PERCENTAGE} y {MAX_DEPOSIT_PERCENTAGE} por ciento"
)
DEPOSIT_DECIMALS_MESSAGE = "Usa máximo 2 decimales"
HOLD_HOURS_MESSAGE = f"El tiempo de apartado debe ser de 1 a {MAX_HOLD_HOURS} horas"
VALIDITY_MESSAGE = f"La vigencia debe ser de 1 a {MAX_RESCHEDULE_VALIDITY}"
TIMEZONE_MESSAGE = "Selecciona una zona horaria válida, por ejemplo America/Mexico_City"


class PolicyFieldRules:
    """The rules of the policies of a hotel (HU-11): the deposit from 0 to 100, hours and validity above 0, a real IANA time zone."""

    @classmethod
    def validated(cls, values: PolicyValues) -> PolicyValues:
        return PolicyValues(
            deposit_percentage=cls._deposit_percentage(values.deposit_percentage),
            hold_hours=cls._whole_number(
                "hold_hours", values.hold_hours, MAX_HOLD_HOURS, HOLD_HOURS_MESSAGE
            ),
            reschedule_validity_value=cls._whole_number(
                "reschedule_validity_value",
                values.reschedule_validity_value,
                MAX_RESCHEDULE_VALIDITY,
                VALIDITY_MESSAGE,
            ),
            reschedule_validity_unit=values.reschedule_validity_unit,
            check_in_time=values.check_in_time.replace(second=0, microsecond=0),
            check_out_time=values.check_out_time.replace(second=0, microsecond=0),
            timezone=cls._timezone(values.timezone),
        )

    @staticmethod
    def _deposit_percentage(percentage: Decimal) -> Decimal:
        if not percentage.is_finite() or not (
            MIN_DEPOSIT_PERCENTAGE <= percentage <= MAX_DEPOSIT_PERCENTAGE
        ):
            raise FieldValidationError("deposit_percentage", DEPOSIT_RANGE_MESSAGE)
        rounded = percentage.quantize(PERCENTAGE_STEP)
        if rounded != percentage:
            raise FieldValidationError("deposit_percentage", DEPOSIT_DECIMALS_MESSAGE)
        return rounded

    @staticmethod
    def _whole_number(field: str, number: int, maximum: int, message: str) -> int:
        if not 1 <= number <= maximum:
            raise FieldValidationError(field, message)
        return number

    @staticmethod
    def _timezone(name: str) -> str:
        return validate_timezone(name)


def validate_timezone(name: str) -> str:
    """The IANA zone trimmed; raises FieldValidationError on `timezone` if it does not exist."""
    zone = name.strip()
    if not zone or len(zone) > MAX_TIMEZONE_LENGTH:
        raise FieldValidationError("timezone", TIMEZONE_MESSAGE)
    try:
        ZoneInfo(zone)
    except ZoneInfoNotFoundError, ValueError, OSError:
        raise FieldValidationError("timezone", TIMEZONE_MESSAGE) from None
    return zone
