"""The lifecycle of a reservation (HU-14, RF-18): valid transitions, allowed actions and rollback.

Later stories (check-in, check-out, cancellation, no-show) reuse this state machine instead of
repeating the rules. The stay flow is linear: «Pendiente de anticipo» -> «Confirmada» ->
«En estancia» -> «Finalizada». «Cancelada» and «No-show» are dead ends.
"""

from enum import StrEnum

from backend.domain.enums import ReservationStatus
from backend.domain.errors import ConflictError

STATUS = ReservationStatus

RESERVATION_STATUS_LABELS: dict[ReservationStatus, str] = {
    STATUS.PENDING_DEPOSIT: "Pendiente de anticipo",
    STATUS.CONFIRMED: "Confirmada",
    STATUS.IN_HOUSE: "En estancia",
    STATUS.COMPLETED: "Finalizada",
    STATUS.CANCELLED: "Cancelada",
    STATUS.NO_SHOW: "No-show",
}

# The statuses of the stay, in order: each one is the «immediate previous» of the next.
STAY_FLOW: tuple[ReservationStatus, ...] = (
    STATUS.PENDING_DEPOSIT,
    STATUS.CONFIRMED,
    STATUS.IN_HOUSE,
    STATUS.COMPLETED,
)

ALLOWED_TRANSITIONS: dict[ReservationStatus, frozenset[ReservationStatus]] = {
    STATUS.PENDING_DEPOSIT: frozenset({STATUS.CONFIRMED, STATUS.CANCELLED}),
    STATUS.CONFIRMED: frozenset({STATUS.IN_HOUSE, STATUS.CANCELLED, STATUS.NO_SHOW}),
    STATUS.IN_HOUSE: frozenset({STATUS.COMPLETED}),
    STATUS.COMPLETED: frozenset(),
    STATUS.CANCELLED: frozenset(),
    STATUS.NO_SHOW: frozenset(),
}


class ReservationAction(StrEnum):
    """What the staff can do with a reservation. The API lists the ones its status allows."""

    REGISTER_PAYMENT = "register_payment"
    CHECK_IN = "check_in"
    CHECK_OUT = "check_out"
    ADD_CHARGE = "add_charge"
    MODIFY = "modify"
    CANCEL = "cancel"
    RESCHEDULE = "reschedule"
    MARK_NO_SHOW = "mark_no_show"
    ROLLBACK_STATUS = "rollback_status"


_ACTIONS_BY_STATUS: dict[ReservationStatus, tuple[ReservationAction, ...]] = {
    STATUS.PENDING_DEPOSIT: (
        ReservationAction.REGISTER_PAYMENT,
        ReservationAction.MODIFY,
        ReservationAction.CANCEL,
    ),
    STATUS.CONFIRMED: (
        ReservationAction.REGISTER_PAYMENT,
        ReservationAction.CHECK_IN,
        ReservationAction.MODIFY,
        ReservationAction.RESCHEDULE,
        ReservationAction.MARK_NO_SHOW,
        ReservationAction.CANCEL,
        ReservationAction.ROLLBACK_STATUS,
    ),
    STATUS.IN_HOUSE: (
        ReservationAction.REGISTER_PAYMENT,
        ReservationAction.ADD_CHARGE,
        ReservationAction.CHECK_OUT,
        ReservationAction.ROLLBACK_STATUS,
    ),
    STATUS.COMPLETED: (ReservationAction.ROLLBACK_STATUS,),
    STATUS.CANCELLED: (),
    STATUS.NO_SHOW: (),
}


def can_transition(current: ReservationStatus, target: ReservationStatus) -> bool:
    return target in ALLOWED_TRANSITIONS[current]


def allowed_actions(status: ReservationStatus) -> tuple[ReservationAction, ...]:
    """The actions the status allows. `REGISTER_PAYMENT` also needs a balance due (see GetReservation)."""
    return _ACTIONS_BY_STATUS[status]


def previous_status(status: ReservationStatus) -> ReservationStatus | None:
    """The immediate previous status of the stay flow: the only one a rollback may go back to.

    «Cancelada» and «No-show» return None: going back would need to take the released rooms again
    (they may be booked by now), so they are final. The first status has no previous one either.
    """
    if status not in STAY_FLOW:
        return None
    position = STAY_FLOW.index(status)
    return STAY_FLOW[position - 1] if position > 0 else None


class InvalidStatusRollbackError(ConflictError):
    """The reservation cannot go back to the requested status: the API answers 409."""

    CODE = "invalid_status_rollback"

    def __init__(self, current: ReservationStatus, requested: ReservationStatus) -> None:
        previous = previous_status(current)
        if previous is None:
            message = f"Una reservación «{RESERVATION_STATUS_LABELS[current]}» no puede regresar de estado"
        else:
            message = (
                "Solo se puede regresar al estado inmediato anterior: "
                f"«{RESERVATION_STATUS_LABELS[previous]}»"
            )
        super().__init__(
            self.CODE, message, {"current": current.value, "requested": requested.value}
        )
