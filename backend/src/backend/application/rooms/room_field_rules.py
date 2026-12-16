from backend.domain.errors import FieldValidationError
from backend.domain.ports import LocationRepository, RoomTypeRepository
from backend.domain.rooms import MAX_ROOM_CODE_LENGTH, MAX_ROOM_NOTES_LENGTH, RoomValues

CODE_REQUIRED_MESSAGE = "Escribe el número o nombre de la habitación"
CODE_TOO_LONG_MESSAGE = (
    f"El número o nombre no puede tener más de {MAX_ROOM_CODE_LENGTH} caracteres"
)
NOTES_TOO_LONG_MESSAGE = f"Las notas no pueden tener más de {MAX_ROOM_NOTES_LENGTH} caracteres"
LOCATION_UNAVAILABLE_MESSAGE = "Selecciona una locación activa del hotel"
ROOM_TYPE_UNAVAILABLE_MESSAGE = "Selecciona un tipo de habitación activo del hotel"


class RoomFieldRules:
    """The rules of the fields of a room: the same when it is created and when it is edited (HU-08).

    `normalized` trims the text and turns blank notes into `None`. `ensure_references_are_usable`
    checks that the location and the type are active and belong to the hotel (a record of another
    hotel is hidden by row-level security, so it looks the same as an unknown one).
    """

    def __init__(self, locations: LocationRepository, room_types: RoomTypeRepository) -> None:
        self._locations = locations
        self._room_types = room_types

    @staticmethod
    def normalized(values: RoomValues) -> RoomValues:
        code = values.code.strip()
        notes = (values.notes or "").strip() or None
        if not code:
            raise FieldValidationError("code", CODE_REQUIRED_MESSAGE)
        if len(code) > MAX_ROOM_CODE_LENGTH:
            raise FieldValidationError("code", CODE_TOO_LONG_MESSAGE)
        if notes is not None and len(notes) > MAX_ROOM_NOTES_LENGTH:
            raise FieldValidationError("notes", NOTES_TOO_LONG_MESSAGE)
        return RoomValues(
            code=code,
            location_id=values.location_id,
            room_type_id=values.room_type_id,
            notes=notes,
            is_active=values.is_active,
        )

    async def ensure_references_are_usable(self, values: RoomValues) -> None:
        if await self._locations.get_active(values.location_id) is None:
            raise FieldValidationError("location_id", LOCATION_UNAVAILABLE_MESSAGE)
        room_type = await self._room_types.get_by_id(values.room_type_id)
        if room_type is None or not room_type.is_active:
            raise FieldValidationError("room_type_id", ROOM_TYPE_UNAVAILABLE_MESSAGE)
