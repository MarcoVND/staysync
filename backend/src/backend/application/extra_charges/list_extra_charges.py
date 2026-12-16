from backend.domain.extra_charges import ExtraCharge
from backend.domain.ports import ExtraChargeRepository


class ListExtraCharges:
    """The charges of the catalog by name: system charges and the ones the hotel added.

    By default only the active ones (what is offered when a charge is applied); the manager's screen
    asks for the inactive ones too so they can be reactivated.
    """

    def __init__(self, extra_charges: ExtraChargeRepository) -> None:
        self._extra_charges = extra_charges

    async def execute(self, *, include_inactive: bool = False) -> list[ExtraCharge]:
        return await self._extra_charges.list_all(include_inactive=include_inactive)
