"""HU-19: the rules of the extra charges of a stay."""

from decimal import Decimal

import pytest

from backend.domain.enums import ReservationStatus
from backend.domain.errors import FieldValidationError
from backend.domain.extra_charges import ExtraCharge
from backend.domain.reservations import (
    ReservationAction,
    ReservationChargeNotAllowedError,
    allowed_actions,
    ensure_can_add_charge,
    validated_new_charge,
)

PET = ExtraCharge(
    id=7, name="Mascota", suggested_amount=Decimal(200), system_code="pet", is_active=True
)
CLOSED = ExtraCharge(
    id=8, name="Desayuno", suggested_amount=Decimal(80), system_code=None, is_active=False
)


def charge(**changes: object):
    values: dict[str, object] = {
        "reservation_id": 1,
        "created_by": 5,
        "charge_type": None,
        "description": "Lavandería",
        "reservation_room_id": None,
        "reservation_room_ids": {10, 11},
        "quantity": 1,
        "unit_amount": Decimal(40),
    }
    return validated_new_charge(**(values | changes))  # type: ignore[arg-type]


def test_only_a_reservation_in_house_accepts_charges():
    ensure_can_add_charge(ReservationStatus.IN_HOUSE)
    for status in ReservationStatus:
        if status is not ReservationStatus.IN_HOUSE:
            assert ReservationAction.ADD_CHARGE not in allowed_actions(status)
            with pytest.raises(ReservationChargeNotAllowedError):
                ensure_can_add_charge(status)


def test_the_refusal_is_in_spanish_and_carries_the_status():
    error = ReservationChargeNotAllowedError(ReservationStatus.CONFIRMED)

    assert error.code == "charge_not_allowed"
    assert "«Confirmada»" in error.message
    assert error.details == {"status": "confirmed"}


def test_a_catalog_charge_takes_the_suggested_amount_unless_adjusted():
    suggested = charge(charge_type=PET, description=None, unit_amount=None)
    adjusted = charge(charge_type=PET, description=None, unit_amount=Decimal("150.50"))

    assert (suggested.extra_charge_type_id, suggested.description) == (7, None)
    assert suggested.unit_amount == Decimal(200)
    assert adjusted.unit_amount == Decimal("150.50")


def test_a_free_charge_trims_the_description():
    assert charge(description="  Lavandería ").description == "Lavandería"


@pytest.mark.parametrize("description", [None, "", "   "])
def test_a_free_charge_requires_a_description(description):
    with pytest.raises(FieldValidationError) as error:
        charge(description=description)

    assert error.value.field == "description"


def test_the_description_has_a_limit():
    with pytest.raises(FieldValidationError) as error:
        charge(description="x" * 256)

    assert error.value.field == "description"


@pytest.mark.parametrize("quantity", [0, -3, 32768])
def test_the_quantity_must_be_above_zero(quantity):
    with pytest.raises(FieldValidationError) as error:
        charge(quantity=quantity)

    assert error.value.field == "quantity"


@pytest.mark.parametrize("amount", [Decimal(-1), Decimal("1.234"), Decimal("NaN"), Decimal(10**10)])
def test_the_amount_is_not_negative_with_two_decimals_at_most(amount):
    with pytest.raises(FieldValidationError) as error:
        charge(unit_amount=amount)

    assert error.value.field == "unit_amount"


def test_a_free_charge_requires_an_amount_and_zero_is_allowed():
    with pytest.raises(FieldValidationError) as error:
        charge(unit_amount=None)

    assert error.value.field == "unit_amount"
    assert charge(unit_amount=Decimal(0)).unit_amount == 0


def test_an_inactive_catalog_charge_is_refused():
    with pytest.raises(FieldValidationError) as error:
        charge(charge_type=CLOSED, description=None)

    assert error.value.field == "extra_charge_type_id"


def test_the_room_is_optional_and_must_belong_to_the_reservation():
    assert charge(reservation_room_id=None).reservation_room_id is None
    assert charge(reservation_room_id=10).reservation_room_id == 10
    with pytest.raises(FieldValidationError) as error:
        charge(reservation_room_id=99)

    assert error.value.field == "reservation_room_id"
    assert error.value.message == "La habitación no pertenece a la reservación"
