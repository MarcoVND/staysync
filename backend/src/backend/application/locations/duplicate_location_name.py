from backend.domain.errors import ConflictError

LOCATION_NAME_UNAVAILABLE = "location_name_unavailable"
LOCATION_NAME_TAKEN_MESSAGE = "Ya existe una locación con ese nombre"


def location_name_taken() -> ConflictError:
    """The 409 whose message appears next to the name field."""
    return ConflictError.on_field(LOCATION_NAME_UNAVAILABLE, "name", LOCATION_NAME_TAKEN_MESSAGE)
