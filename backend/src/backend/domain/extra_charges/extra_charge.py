from dataclasses import dataclass
from decimal import Decimal

MAX_EXTRA_CHARGE_NAME_LENGTH = 80  # column `extra_charge_types.name`
ADDITIONAL_PERSON_SYSTEM_CODE = (
    "additional_person"  # the charge of the people added at the check-in
)
LATE_CHECKOUT_SYSTEM_CODE = "late_checkout"  # the charge suggested when the guest leaves late


@dataclass(frozen=True, slots=True)
class ExtraChargeValues:
    """The editable fields of a charge of the catalog: what is created, edited and audited.

    The suggested amount is only a suggestion: whoever applies the charge can adjust it.
    """

    name: str
    suggested_amount: Decimal
    is_active: bool = True

    def as_audited_fields(self) -> dict[str, object]:
        return {
            "name": self.name,
            "suggested_amount": self.suggested_amount,
            "is_active": self.is_active,
        }


@dataclass(frozen=True, slots=True)
class ExtraCharge:
    """A charge of the catalog. `system_code` marks the ones the system finds by themselves (late check-out)."""

    id: int
    name: str
    suggested_amount: Decimal
    system_code: str | None
    is_active: bool

    @property
    def is_system(self) -> bool:
        return self.system_code is not None

    def values(self) -> ExtraChargeValues:
        return ExtraChargeValues(
            name=self.name, suggested_amount=self.suggested_amount, is_active=self.is_active
        )
