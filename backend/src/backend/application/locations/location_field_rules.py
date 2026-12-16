from backend.domain.errors import FieldValidationError
from backend.domain.locations import (
    MAX_LOCATION_ADDRESS_LENGTH,
    MAX_LOCATION_NAME_LENGTH,
    LocationValues,
)

NAME_REQUIRED_MESSAGE = "Escribe el nombre de la locación"
NAME_TOO_LONG_MESSAGE = f"El nombre no puede tener más de {MAX_LOCATION_NAME_LENGTH} caracteres"
ADDRESS_REQUIRED_MESSAGE = "Escribe la dirección de la locación"
ADDRESS_TOO_LONG_MESSAGE = (
    f"La dirección no puede tener más de {MAX_LOCATION_ADDRESS_LENGTH} caracteres"
)


class LocationFieldRules:
    """The rules of the fields of a location: the same when it is created and when it is edited."""

    @staticmethod
    def validate(values: LocationValues) -> None:
        if not values.name:
            raise FieldValidationError("name", NAME_REQUIRED_MESSAGE)
        if len(values.name) > MAX_LOCATION_NAME_LENGTH:
            raise FieldValidationError("name", NAME_TOO_LONG_MESSAGE)
        if not values.address:
            raise FieldValidationError("address", ADDRESS_REQUIRED_MESSAGE)
        if len(values.address) > MAX_LOCATION_ADDRESS_LENGTH:
            raise FieldValidationError("address", ADDRESS_TOO_LONG_MESSAGE)
