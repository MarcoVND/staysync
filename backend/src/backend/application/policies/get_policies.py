from backend.application.shared.require_found import require_found
from backend.domain.policies import HotelPolicies
from backend.domain.ports import HotelPoliciesRepository


class GetPolicies:
    """The policies of the hotel with who changed them last: what the screen shows and what HU-13 will read."""

    def __init__(self, policies: HotelPoliciesRepository) -> None:
        self._policies = policies

    async def execute(self) -> HotelPolicies:
        return require_found("policies", await self._policies.get())
