import re

from backend.domain.errors import FieldValidationError
from backend.domain.guests import (
    MAX_GUEST_EMAIL_LENGTH,
    MAX_GUEST_NAME_LENGTH,
    MAX_GUEST_NOTES_LENGTH,
    MAX_GUEST_ORIGIN_LENGTH,
    MAX_GUEST_PHONE_LENGTH,
    MIN_PHONE_DIGITS,
    GuestValues,
)

NAME_REQUIRED_MESSAGE = "Escribe el nombre del huésped"
NAME_TOO_LONG_MESSAGE = f"El nombre no puede tener más de {MAX_GUEST_NAME_LENGTH} caracteres"
PHONE_REQUIRED_MESSAGE = "Escribe el teléfono del huésped"
PHONE_TOO_LONG_MESSAGE = f"El teléfono no puede tener más de {MAX_GUEST_PHONE_LENGTH} caracteres"
PHONE_INVALID_MESSAGE = f"El teléfono debe tener al menos {MIN_PHONE_DIGITS} dígitos"
EMAIL_TOO_LONG_MESSAGE = f"El correo no puede tener más de {MAX_GUEST_EMAIL_LENGTH} caracteres"
EMAIL_INVALID_MESSAGE = "Escribe un correo válido"
ORIGIN_TOO_LONG_MESSAGE = (
    f"La procedencia no puede tener más de {MAX_GUEST_ORIGIN_LENGTH} caracteres"
)
NOTES_TOO_LONG_MESSAGE = f"Las notas no pueden tener más de {MAX_GUEST_NOTES_LENGTH} caracteres"

PHONE_CHARACTERS = re.compile(r"^[0-9+()\-.\s]+$")
EMAIL_SHAPE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _blank_to_none(value: str | None) -> str | None:
    stripped = (value or "").strip()
    return stripped or None


class GuestFieldRules:
    """The rules of the fields of a guest: the same when it is created, edited or typed in a reservation."""

    @staticmethod
    def normalized(values: GuestValues) -> GuestValues:
        """The values trimmed, with the empty optional ones as `None`; raises FieldValidationError if one is wrong."""
        cleaned = GuestValues(
            full_name=values.full_name.strip(),
            phone=values.phone.strip(),
            email=_blank_to_none(values.email),
            origin=_blank_to_none(values.origin),
            notes=_blank_to_none(values.notes),
        )
        GuestFieldRules._validate(cleaned)
        return cleaned

    @staticmethod
    def _validate(values: GuestValues) -> None:
        if not values.full_name:
            raise FieldValidationError("full_name", NAME_REQUIRED_MESSAGE)
        if len(values.full_name) > MAX_GUEST_NAME_LENGTH:
            raise FieldValidationError("full_name", NAME_TOO_LONG_MESSAGE)
        if not values.phone:
            raise FieldValidationError("phone", PHONE_REQUIRED_MESSAGE)
        if len(values.phone) > MAX_GUEST_PHONE_LENGTH:
            raise FieldValidationError("phone", PHONE_TOO_LONG_MESSAGE)
        digits = sum(char.isdigit() for char in values.phone)
        if not PHONE_CHARACTERS.match(values.phone) or digits < MIN_PHONE_DIGITS:
            raise FieldValidationError("phone", PHONE_INVALID_MESSAGE)
        if values.email is not None:
            if len(values.email) > MAX_GUEST_EMAIL_LENGTH:
                raise FieldValidationError("email", EMAIL_TOO_LONG_MESSAGE)
            if not EMAIL_SHAPE.match(values.email):
                raise FieldValidationError("email", EMAIL_INVALID_MESSAGE)
        if values.origin is not None and len(values.origin) > MAX_GUEST_ORIGIN_LENGTH:
            raise FieldValidationError("origin", ORIGIN_TOO_LONG_MESSAGE)
        if values.notes is not None and len(values.notes) > MAX_GUEST_NOTES_LENGTH:
            raise FieldValidationError("notes", NOTES_TOO_LONG_MESSAGE)
