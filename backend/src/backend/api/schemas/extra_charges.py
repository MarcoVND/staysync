from decimal import Decimal

from pydantic import BaseModel, Field

from backend.domain.extra_charges import ExtraCharge


class ExtraChargeResponse(BaseModel):
    """A charge of the catalog. The amount is a decimal string with two decimals («150.00»), never a float.

    `is_system` marks the charges the system finds by themselves (such as the late check-out): they
    cannot be deactivated.
    """

    id: int
    name: str
    suggested_amount: Decimal
    is_system: bool
    is_active: bool

    @classmethod
    def from_extra_charge(cls, charge: ExtraCharge) -> ExtraChargeResponse:
        return cls(
            id=charge.id,
            name=charge.name,
            suggested_amount=charge.suggested_amount,
            is_system=charge.is_system,
            is_active=charge.is_active,
        )


class CreateExtraChargeRequest(BaseModel):
    """Shape only; the business rules (length, decimals, sign) live in `ExtraChargeFieldRules`, so the messages are one."""

    name: str = Field(min_length=1)
    suggested_amount: Decimal = Field(default=Decimal(0), allow_inf_nan=False)


class UpdateExtraChargeRequest(BaseModel):
    """A partial update: only the fields sent change; a `null` counts as not sent."""

    name: str | None = Field(default=None, min_length=1)
    suggested_amount: Decimal | None = Field(default=None, allow_inf_nan=False)
    is_active: bool | None = None

    def sent_changes(self) -> dict[str, object]:
        return {
            field: getattr(self, field)
            for field in self.model_fields_set
            if getattr(self, field) is not None
        }
