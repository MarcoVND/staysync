from backend.domain.errors import ConflictError
from backend.domain.rooms import BlockingReservation

ROOM_CODE_UNAVAILABLE = "room_code_unavailable"
ROOM_CODE_TAKEN_MESSAGE = "Ya existe una habitación con ese número o nombre en la locación"
ROOM_HAS_ACTIVE_RESERVATIONS = "room_has_active_reservations"
DEACTIVATION_BLOCKED_MESSAGE = "No se puede desactivar: tiene reservaciones futuras activas"
MOVE_BLOCKED_MESSAGE = (
    "No se puede cambiar la locación ni el tipo: tiene reservaciones futuras activas"
)


def room_code_taken() -> ConflictError:
    """The 409 whose message appears next to the code field."""
    return ConflictError.on_field(ROOM_CODE_UNAVAILABLE, "code", ROOM_CODE_TAKEN_MESSAGE)


def room_held_by_reservations(
    message: str, reservations: list[BlockingReservation]
) -> ConflictError:
    """The 409 that lists the folios holding the room, so the screen can link to them."""
    return ConflictError(
        ROOM_HAS_ACTIVE_RESERVATIONS,
        message,
        {"reservations": [{"id": found.id, "folio": found.folio} for found in reservations]},
    )
