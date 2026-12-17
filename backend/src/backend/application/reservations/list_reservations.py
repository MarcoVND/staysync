from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import ReservationReader
from backend.domain.reservations import ReservationFilters, ReservationSummary


class ListReservations:
    """The reservations list with its filters, search and total/paid/balance (HU-14, RF-18)."""

    def __init__(self, reader: ReservationReader) -> None:
        self._reader = reader

    async def execute(
        self, filters: ReservationFilters, page_request: PageRequest
    ) -> Page[ReservationSummary]:
        return await self._reader.search(filters, page_request)
