from decimal import Decimal

from backend.domain.errors import FieldValidationError
from backend.domain.room_types import (
    MAX_CAPACITY,
    MAX_MONEY,
    MAX_ROOM_TYPE_DESCRIPTION_LENGTH,
    MAX_ROOM_TYPE_NAME_LENGTH,
    MIN_INCLUDED_CAPACITY,
    MONEY_STEP,
    RoomTypeValues,
)

NAME_REQUIRED_MESSAGE = "Escribe el nombre del tipo de habitación"
NAME_TOO_LONG_MESSAGE = f"El nombre no puede tener más de {MAX_ROOM_TYPE_NAME_LENGTH} caracteres"
DESCRIPTION_TOO_LONG_MESSAGE = (
    f"La descripción no puede tener más de {MAX_ROOM_TYPE_DESCRIPTION_LENGTH} caracteres"
)
INCLUDED_CAPACITY_MIN_MESSAGE = f"La capacidad incluida debe ser al menos {MIN_INCLUDED_CAPACITY}"
CAPACITY_TOO_LARGE_MESSAGE = f"La capacidad no puede ser mayor que {MAX_CAPACITY}"
MAX_CAPACITY_BELOW_INCLUDED_MESSAGE = "La capacidad máxima no puede ser menor que la incluida"
BASE_PRICE_NEGATIVE_MESSAGE = "El precio base no puede ser negativo"
EXTRA_PERSON_PRICE_NEGATIVE_MESSAGE = "El costo por persona extra no puede ser negativo"
MONEY_DECIMALS_MESSAGE = "Usa máximo 2 decimales"
MONEY_TOO_LARGE_MESSAGE = "El monto es demasiado grande"


class RoomTypeFieldRules:
    """The rules of the fields of a room type: the same when it is created and when it is edited.

    `validated` returns the values ready to store: trimmed text, a blank description as `None`
    and prices with exactly two decimals, so «800» and «800.00» are the same value everywhere
    (comparison, database and audit log).
    """

    @classmethod
    def validated(cls, values: RoomTypeValues) -> RoomTypeValues:
        name = values.name.strip()
        description = (values.description or "").strip() or None
        if not name:
            raise FieldValidationError("name", NAME_REQUIRED_MESSAGE)
        if len(name) > MAX_ROOM_TYPE_NAME_LENGTH:
            raise FieldValidationError("name", NAME_TOO_LONG_MESSAGE)
        if description is not None and len(description) > MAX_ROOM_TYPE_DESCRIPTION_LENGTH:
            raise FieldValidationError("description", DESCRIPTION_TOO_LONG_MESSAGE)
        cls._validate_capacities(values.included_capacity, values.max_capacity)
        base_price = cls._money("base_price", values.base_price, BASE_PRICE_NEGATIVE_MESSAGE)
        extra_person_price = cls._money(
            "extra_person_price", values.extra_person_price, EXTRA_PERSON_PRICE_NEGATIVE_MESSAGE
        )
        return RoomTypeValues(
            name=name,
            category=values.category,
            description=description,
            included_capacity=values.included_capacity,
            max_capacity=values.max_capacity,
            base_price=base_price,
            extra_person_price=extra_person_price,
            is_active=values.is_active,
        )

    @staticmethod
    def _validate_capacities(included: int, maximum: int) -> None:
        if included < MIN_INCLUDED_CAPACITY:
            raise FieldValidationError("included_capacity", INCLUDED_CAPACITY_MIN_MESSAGE)
        if included > MAX_CAPACITY:
            raise FieldValidationError("included_capacity", CAPACITY_TOO_LARGE_MESSAGE)
        if maximum < included:
            raise FieldValidationError("max_capacity", MAX_CAPACITY_BELOW_INCLUDED_MESSAGE)
        if maximum > MAX_CAPACITY:
            raise FieldValidationError("max_capacity", CAPACITY_TOO_LARGE_MESSAGE)

    @staticmethod
    def _money(field: str, amount: Decimal, negative_message: str) -> Decimal:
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
