"""In-memory stand-ins of the policies and the extra charge catalog (HU-11)."""

from dataclasses import replace
from datetime import UTC, datetime, time
from decimal import Decimal

from backend.domain.enums import ValidityUnit
from backend.domain.errors import DuplicateNameError
from backend.domain.extra_charges import ExtraCharge, ExtraChargeValues
from backend.domain.policies import HotelPolicies, PolicyValues
from backend.domain.ports import ExtraChargeRepository, HotelPoliciesRepository

DEFAULT_POLICIES = PolicyValues(
    deposit_percentage=Decimal("50.00"),
    hold_hours=24,
    reschedule_validity_value=3,
    reschedule_validity_unit=ValidityUnit.MONTH,
    check_in_time=time(15, 0),
    check_out_time=time(12, 0),
    timezone="America/Mexico_City",
)


class InMemoryHotelPoliciesRepository(HotelPoliciesRepository):
    def __init__(self, values: PolicyValues = DEFAULT_POLICIES) -> None:
        self.policies = HotelPolicies(
            hotel_id=1,
            values=values,
            updated_by_id=None,
            updated_by_name=None,
            updated_at=datetime(2026, 1, 1, tzinfo=UTC),
        )
        self.saves = 0
        self.user_names = {7: "Ana López"}

    async def get(self) -> HotelPolicies | None:
        return self.policies

    async def save(self, values: PolicyValues, updated_by: int | None) -> HotelPolicies:
        self.saves += 1
        self.policies = replace(
            self.policies,
            values=values,
            updated_by_id=updated_by,
            updated_by_name=self.user_names.get(updated_by) if updated_by else None,
            updated_at=datetime(2026, 1, 2, tzinfo=UTC),
        )
        return self.policies


class InMemoryExtraChargeRepository(ExtraChargeRepository):
    def __init__(self) -> None:
        self.charges: dict[int, ExtraCharge] = {}
        self.writes = 0

    def seed(self, charge: ExtraCharge) -> ExtraCharge:
        self.charges[charge.id] = charge
        return charge

    def _name_taken(self, name: str, except_id: int | None = None) -> bool:
        return any(
            other.name.lower() == name.lower()
            for other in self.charges.values()
            if other.id != except_id
        )

    async def list_all(self, *, include_inactive: bool) -> list[ExtraCharge]:
        found = [c for c in self.charges.values() if include_inactive or c.is_active]
        return sorted(found, key=lambda c: (c.name.lower(), c.id))

    async def get_by_id(self, extra_charge_id: int) -> ExtraCharge | None:
        return self.charges.get(extra_charge_id)

    async def get_by_system_code(self, system_code: str) -> ExtraCharge | None:
        return next((c for c in self.charges.values() if c.system_code == system_code), None)

    async def add(self, values: ExtraChargeValues) -> ExtraCharge:
        if self._name_taken(values.name):
            raise DuplicateNameError
        self.writes += 1
        return self.seed(
            ExtraCharge(
                len(self.charges) + 1, values.name, values.suggested_amount, None, values.is_active
            )
        )

    async def update(self, extra_charge_id: int, values: ExtraChargeValues) -> ExtraCharge:
        if self._name_taken(values.name, except_id=extra_charge_id):
            raise DuplicateNameError
        self.writes += 1
        self.charges[extra_charge_id] = replace(
            self.charges[extra_charge_id],
            name=values.name,
            suggested_amount=values.suggested_amount,
            is_active=values.is_active,
        )
        return self.charges[extra_charge_id]
