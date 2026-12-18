from dataclasses import replace

from backend.domain.cash import CashCutRow, CashShiftFilters
from backend.domain.errors import FieldValidationError
from backend.domain.pagination import Page, PageRequest
from backend.domain.ports import CashShiftReader
from backend.domain.users import User, UserRole

INVERTED_DATES_MESSAGE = "La fecha final no puede ser anterior a la inicial"


class ListCashCuts:
    """The history of closed shifts (HU-23): the manager sees all of them and filters by user, location and dates.

    The receptionist is forced to their own shifts whatever `user_id` they send.
    """

    def __init__(self, reader: CashShiftReader) -> None:
        self._reader = reader

    async def execute(
        self, filters: CashShiftFilters, page_request: PageRequest, viewer: User
    ) -> Page[CashCutRow]:
        if (
            filters.date_from is not None
            and filters.date_to is not None
            and filters.date_to < filters.date_from
        ):
            raise FieldValidationError("to", INVERTED_DATES_MESSAGE)
        if viewer.role is not UserRole.MANAGER:
            filters = replace(filters, user_id=viewer.id)
        return await self._reader.search_closed(filters, page_request)
