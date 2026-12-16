from datetime import datetime, time
from decimal import Decimal
from typing import Annotated

from pydantic import BaseModel, Field, PlainSerializer

from backend.domain.enums import ValidityUnit
from backend.domain.policies import HotelPolicies, PolicyValues

# Hours and minutes, «15:00»: the policies have no seconds.
ClockTime = Annotated[time, PlainSerializer(lambda value: value.strftime("%H:%M"), return_type=str)]


class PoliciesUpdater(BaseModel):
    """Who changed the policies last."""

    id: int
    full_name: str


class PoliciesResponse(BaseModel):
    """The policies of the hotel. `updated_by` is empty until someone changes the defaults."""

    deposit_percentage: Decimal
    hold_hours: int
    reschedule_validity_value: int
    reschedule_validity_unit: ValidityUnit
    check_in_time: ClockTime
    check_out_time: ClockTime
    timezone: str
    updated_by: PoliciesUpdater | None
    updated_at: datetime

    @classmethod
    def from_policies(cls, policies: HotelPolicies) -> PoliciesResponse:
        values = policies.values
        updater = (
            PoliciesUpdater(id=policies.updated_by_id, full_name=policies.updated_by_name)
            if policies.updated_by_id is not None and policies.updated_by_name is not None
            else None
        )
        return cls(
            deposit_percentage=values.deposit_percentage,
            hold_hours=values.hold_hours,
            reschedule_validity_value=values.reschedule_validity_value,
            reschedule_validity_unit=values.reschedule_validity_unit,
            check_in_time=values.check_in_time,
            check_out_time=values.check_out_time,
            timezone=values.timezone,
            updated_by=updater,
            updated_at=policies.updated_at,
        )


class UpdatePoliciesRequest(BaseModel):
    """`PUT` replaces every policy, so every field is required. Shape only; the ranges live in `PolicyFieldRules`."""

    deposit_percentage: Decimal = Field(allow_inf_nan=False)
    hold_hours: int
    reschedule_validity_value: int
    reschedule_validity_unit: ValidityUnit
    check_in_time: time
    check_out_time: time
    timezone: str

    def to_values(self) -> PolicyValues:
        return PolicyValues(
            deposit_percentage=self.deposit_percentage,
            hold_hours=self.hold_hours,
            reschedule_validity_value=self.reschedule_validity_value,
            reschedule_validity_unit=self.reschedule_validity_unit,
            check_in_time=self.check_in_time,
            check_out_time=self.check_out_time,
            timezone=self.timezone,
        )
