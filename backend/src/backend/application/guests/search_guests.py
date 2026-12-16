from backend.domain.guests import MAX_SEARCH_RESULTS, Guest, search_terms
from backend.domain.ports import GuestRepository


class SearchGuests:
    """Finds registered guests while the receptionist types (RF-15).

    Every word of the search must appear in the name, the phone or the email, ignoring letter case
    and accents. An empty search lists the first guests by name.
    """

    def __init__(self, guests: GuestRepository) -> None:
        self._guests = guests

    async def execute(self, query: str | None, limit: int = MAX_SEARCH_RESULTS) -> list[Guest]:
        return await self._guests.search(search_terms(query), min(limit, MAX_SEARCH_RESULTS))
