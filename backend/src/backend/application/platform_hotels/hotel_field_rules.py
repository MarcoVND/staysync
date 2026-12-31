import re

from backend.domain.errors import FieldValidationError
from backend.domain.hotels import (
    MAX_HOTEL_CONTACT_EMAIL_LENGTH,
    MAX_HOTEL_CONTACT_PHONE_LENGTH,
    MAX_HOTEL_NAME_LENGTH,
    HotelContact,
)

NAME_REQUIRED_MESSAGE = "Escribe el nombre del hotel"
NAME_TOO_LONG_MESSAGE = f"El nombre no puede tener más de {MAX_HOTEL_NAME_LENGTH} caracteres"
EMAIL_TOO_LONG_MESSAGE = (
    f"El correo no puede tener más de {MAX_HOTEL_CONTACT_EMAIL_LENGTH} caracteres"
)
EMAIL_INVALID_MESSAGE = "Escribe un correo válido"
MIN_PHONE_DIGITS = 7
PHONE_TOO_LONG_MESSAGE = (
    f"El teléfono no puede tener más de {MAX_HOTEL_CONTACT_PHONE_LENGTH} caracteres"
)
PHONE_INVALID_MESSAGE = f"El teléfono debe tener al menos {MIN_PHONE_DIGITS} dígitos"

_PHONE_CHARACTERS = re.compile(r"^[0-9+()\-.\s]+$")
_EMAIL_SHAPE = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _blank_to_none(value: str | None) -> str | None:
    stripped = (value or "").strip()
    return stripped or None


def normalized_contact(
    name: str, contact_email: str | None, contact_phone: str | None
) -> HotelContact:
    """Trimmed values, with an empty contact as `None`; raises FieldValidationError if one is wrong.

    The email is stored in lower case, like every email of StaySync.
    """
    email = _blank_to_none(contact_email)
    contact = HotelContact(
        name=name.strip(),
        contact_email=email.lower() if email else None,
        contact_phone=_blank_to_none(contact_phone),
    )
    if not contact.name:
        raise FieldValidationError("name", NAME_REQUIRED_MESSAGE)
    if len(contact.name) > MAX_HOTEL_NAME_LENGTH:
        raise FieldValidationError("name", NAME_TOO_LONG_MESSAGE)
    if contact.contact_email is not None:
        if len(contact.contact_email) > MAX_HOTEL_CONTACT_EMAIL_LENGTH:
            raise FieldValidationError("contact_email", EMAIL_TOO_LONG_MESSAGE)
        if not _EMAIL_SHAPE.match(contact.contact_email):
            raise FieldValidationError("contact_email", EMAIL_INVALID_MESSAGE)
    if contact.contact_phone is not None:
        if len(contact.contact_phone) > MAX_HOTEL_CONTACT_PHONE_LENGTH:
            raise FieldValidationError("contact_phone", PHONE_TOO_LONG_MESSAGE)
        digits = sum(char.isdigit() for char in contact.contact_phone)
        if not _PHONE_CHARACTERS.match(contact.contact_phone) or digits < MIN_PHONE_DIGITS:
            raise FieldValidationError("contact_phone", PHONE_INVALID_MESSAGE)
    return contact
