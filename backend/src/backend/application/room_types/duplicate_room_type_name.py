from backend.domain.errors import ConflictError

ROOM_TYPE_NAME_UNAVAILABLE = "room_type_name_unavailable"
ROOM_TYPE_NAME_TAKEN_MESSAGE = "Ya existe un tipo de habitación con ese nombre"


def room_type_name_taken() -> ConflictError:
    """The 409 whose message appears next to the name field."""
    return ConflictError.on_field(ROOM_TYPE_NAME_UNAVAILABLE, "name", ROOM_TYPE_NAME_TAKEN_MESSAGE)
