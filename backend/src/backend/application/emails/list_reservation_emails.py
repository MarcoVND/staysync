from backend.application.shared.require_found import require_found
from backend.domain.emails import EmailLogEntry
from backend.domain.ports import EmailLogReader


class ListReservationEmails:
    """The «Correos enviados» tab: every email tied to the reservation, the newest first (HU-29, RF-46)."""

    def __init__(self, email_log: EmailLogReader) -> None:
        self._email_log = email_log

    async def execute(self, reservation_id: int) -> list[EmailLogEntry]:
        return require_found(
            "reservation", await self._email_log.list_by_reservation(reservation_id)
        )
