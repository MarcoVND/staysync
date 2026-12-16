from backend.domain.errors import ConflictError

EXTRA_CHARGE_NAME_UNAVAILABLE = "extra_charge_name_unavailable"
EXTRA_CHARGE_NAME_TAKEN_MESSAGE = "Ya existe un cargo extra con ese nombre"


def extra_charge_name_taken() -> ConflictError:
    """The 409 whose message appears next to the name field."""
    return ConflictError.on_field(
        EXTRA_CHARGE_NAME_UNAVAILABLE, "name", EXTRA_CHARGE_NAME_TAKEN_MESSAGE
    )
