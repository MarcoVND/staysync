from backend.domain.errors import ConflictError

SEASON_NAME_UNAVAILABLE = "season_name_unavailable"
SEASON_NAME_TAKEN_MESSAGE = "Ya existe una temporada con ese nombre"


def season_name_taken() -> ConflictError:
    """The 409 whose message appears next to the name field."""
    return ConflictError.on_field(SEASON_NAME_UNAVAILABLE, "name", SEASON_NAME_TAKEN_MESSAGE)
