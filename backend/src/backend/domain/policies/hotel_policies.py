from dataclasses import dataclass
from datetime import datetime, time
from decimal import Decimal

from backend.domain.enums import ValidityUnit

MIN_DEPOSIT_PERCENTAGE = Decimal(0)
MAX_DEPOSIT_PERCENTAGE = Decimal(100)
PERCENTAGE_STEP = Decimal("0.01")  # numeric(5,2)
MAX_HOLD_HOURS = 8760  # a year: the column is smallint, and no hold lasts longer than this
MAX_RESCHEDULE_VALIDITY = 999  # days or months
MAX_TIMEZONE_LENGTH = 50  # column `hotel_settings.timezone`


@dataclass(frozen=True, slots=True)
class PolicyValues:
    """The editable policies of a hotel: what is saved and what the audit log stores.

    They apply to the reservations created from now on: each reservation keeps its own copy of the
    deposit percentage (`reservations.deposit_percentage`), so a change never alters one that exists.
    """

    deposit_percentage: Decimal
    hold_hours: int
    reschedule_validity_value: int
    reschedule_validity_unit: ValidityUnit
    check_in_time: time
    check_out_time: time
    timezone: str

    def as_audited_fields(self) -> dict[str, object]:
        return {
            "deposit_percentage": self.deposit_percentage,
            "hold_hours": self.hold_hours,
            "reschedule_validity_value": self.reschedule_validity_value,
            "reschedule_validity_unit": self.reschedule_validity_unit,
            "check_in_time": self.check_in_time.strftime("%H:%M"),
            "check_out_time": self.check_out_time.strftime("%H:%M"),
            "timezone": self.timezone,
        }


@dataclass(frozen=True, slots=True)
class HotelPolicies:
    """The policies of the hotel and who changed them last (`updated_by` is empty until the first change)."""

    hotel_id: int
    values: PolicyValues
    updated_by_id: int | None
    updated_by_name: str | None
    updated_at: datetime
