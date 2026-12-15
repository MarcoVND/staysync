from backend.domain.errors import EmailUnavailableError, FieldValidationError
from backend.domain.locations import Location
from backend.domain.ports import LocationRepository, UserRepository
from backend.domain.users import MAX_FULL_NAME_LENGTH, UserRole, is_valid_email

NAME_REQUIRED_MESSAGE = "Escribe el nombre del usuario"
NAME_TOO_LONG_MESSAGE = f"El nombre no puede tener más de {MAX_FULL_NAME_LENGTH} caracteres"
EMAIL_INVALID_MESSAGE = "Escribe un correo válido"
LOCATION_REQUIRED_MESSAGE = "Selecciona la locación del personal de limpieza"
LOCATION_NOT_ALLOWED_MESSAGE = "Solo el personal de limpieza tiene una locación asignada"
LOCATION_UNAVAILABLE_MESSAGE = "Selecciona una locación activa del hotel"


class UserFieldRules:
    """The rules of the fields of a user, the same when it is created and when it is edited (HU-03, HU-04).

    `location_id` is required for housekeeping (an active location of the hotel) and rejected for
    the other roles, so a stored location always means "where this person cleans".
    """

    def __init__(self, users: UserRepository, locations: LocationRepository) -> None:
        self._users = users
        self._locations = locations

    @staticmethod
    def validate_name_and_email(full_name: str, normalized_email: str) -> None:
        if not full_name:
            raise FieldValidationError("full_name", NAME_REQUIRED_MESSAGE)
        if len(full_name) > MAX_FULL_NAME_LENGTH:
            raise FieldValidationError("full_name", NAME_TOO_LONG_MESSAGE)
        if not is_valid_email(normalized_email):
            raise FieldValidationError("email", EMAIL_INVALID_MESSAGE)

    async def resolve_location(self, role: UserRole, location_id: int | None) -> Location | None:
        """The active location a user of that role gets; raises 422 if the pair is not valid."""
        if role is not UserRole.HOUSEKEEPING:
            if location_id is not None:
                raise FieldValidationError("location_id", LOCATION_NOT_ALLOWED_MESSAGE)
            return None
        if location_id is None:
            raise FieldValidationError("location_id", LOCATION_REQUIRED_MESSAGE)
        location = await self._locations.get_active(location_id)
        if (
            location is None
        ):  # unknown, inactive, or of another hotel (hidden by row-level security)
            raise FieldValidationError("location_id", LOCATION_UNAVAILABLE_MESSAGE)
        return location

    async def ensure_email_is_free(self, normalized_email: str) -> None:
        # The lookup crosses hotels on purpose: an email identifies one account in all of StaySync.
        if await self._users.find_hotel_access_by_email(normalized_email) is not None:
            raise EmailUnavailableError
