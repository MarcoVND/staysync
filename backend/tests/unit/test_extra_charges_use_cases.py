"""HU-11 without a database: the rules of the extra charge catalog and of the system charges."""

from decimal import Decimal

import pytest

from backend.application.extra_charges import (
    CreateExtraCharge,
    CreateExtraChargeCommand,
    ExtraChargeFieldRules,
    ListExtraCharges,
    UpdateExtraCharge,
    UpdateExtraChargeCommand,
)
from backend.domain.audit import AuditActor
from backend.domain.errors import ConflictError, FieldValidationError, ResourceNotFoundError
from backend.domain.extra_charges import ExtraCharge, ExtraChargeValues
from tests.unit.fakes import RecordingAuditLog
from tests.unit.policy_fakes import InMemoryExtraChargeRepository

ACTOR = AuditActor.hotel_user(1)
LATE = ExtraCharge(1, "Salida tardía", Decimal("200.00"), "late_checkout", True)
PET = ExtraCharge(2, "Mascota", Decimal("100.00"), None, True)


@pytest.fixture
def charges() -> InMemoryExtraChargeRepository:
    repository = InMemoryExtraChargeRepository()
    repository.seed(LATE)
    repository.seed(PET)
    return repository


@pytest.fixture
def audit_log() -> RecordingAuditLog:
    return RecordingAuditLog()


@pytest.fixture
def create_charge(charges, audit_log) -> CreateExtraCharge:
    return CreateExtraCharge(charges, audit_log)


@pytest.fixture
def update_charge(charges, audit_log) -> UpdateExtraCharge:
    return UpdateExtraCharge(charges, audit_log)


# --- Field rules ---


def test_the_name_is_trimmed_and_the_amount_gets_two_decimals():
    validated = ExtraChargeFieldRules.validated(ExtraChargeValues("  Desayuno ", Decimal("80")))

    assert (validated.name, validated.suggested_amount) == ("Desayuno", Decimal("80.00"))


@pytest.mark.parametrize(
    ("name", "amount", "field", "message"),
    [
        ("  ", "1", "name", "Escribe el nombre del cargo"),
        ("x" * 81, "1", "name", "El nombre no puede tener más de 80 caracteres"),
        ("Cargo", "-1", "suggested_amount", "El monto sugerido no puede ser negativo"),
        ("Cargo", "1.999", "suggested_amount", "Usa máximo 2 decimales"),
        ("Cargo", "1000000000", "suggested_amount", "El monto es demasiado grande"),
    ],
)
def test_invalid_values_name_the_field(name: str, amount: str, field: str, message: str):
    with pytest.raises(FieldValidationError) as error:
        ExtraChargeFieldRules.validated(ExtraChargeValues(name, Decimal(amount)))

    assert (error.value.field, error.value.message) == (field, message)


def test_a_free_charge_is_valid():
    assert (
        ExtraChargeFieldRules.validated(ExtraChargeValues("Cortesía", Decimal(0))).suggested_amount
        == 0
    )


# --- Create ---


async def test_creating_adds_an_active_charge_without_system_code_and_audits_it(
    create_charge, audit_log
):
    created = await create_charge.execute(
        CreateExtraChargeCommand(" Desayuno ", Decimal("80"), ACTOR)
    )

    assert (created.name, created.system_code, created.is_active, created.is_system) == (
        "Desayuno",
        None,
        True,
        False,
    )
    [entry] = audit_log.entries
    assert (entry.action, entry.entity_type, entry.entity_id) == (
        "extra_charge_created",
        "extra_charge_type",
        3,
    )
    assert entry.new_values == {"name": "Desayuno", "suggested_amount": "80.00", "is_active": True}


async def test_a_repeated_name_without_regard_to_case_is_a_conflict_next_to_the_field(
    create_charge, audit_log
):
    with pytest.raises(ConflictError) as error:
        await create_charge.execute(CreateExtraChargeCommand("MASCOTA", Decimal(1), ACTOR))

    assert error.value.code == "extra_charge_name_unavailable"
    assert error.value.details == {"name": ["Ya existe un cargo extra con ese nombre"]}
    assert audit_log.entries == []


# --- Update ---


async def test_a_system_charge_cannot_be_deactivated(update_charge, charges, audit_log):
    with pytest.raises(ConflictError) as error:
        await update_charge.execute(UpdateExtraChargeCommand(1, ACTOR, is_active=False))

    assert error.value.code == "extra_charge_is_system"
    assert error.value.message == "Los cargos del sistema no se pueden desactivar"
    assert charges.charges[1].is_active
    assert audit_log.entries == []


async def test_a_system_charge_can_be_renamed_and_repriced_but_keeps_its_code(
    update_charge, audit_log
):
    updated = await update_charge.execute(
        UpdateExtraChargeCommand(1, ACTOR, name="Check-out tardío", suggested_amount=Decimal("250"))
    )

    assert (updated.name, updated.suggested_amount, updated.system_code) == (
        "Check-out tardío",
        Decimal("250.00"),
        "late_checkout",
    )
    [entry] = audit_log.entries
    assert entry.action == "extra_charge_updated"
    assert entry.old_values == {"name": "Salida tardía", "suggested_amount": "200.00"}
    assert entry.new_values == {"name": "Check-out tardío", "suggested_amount": "250.00"}


async def test_a_charge_of_the_hotel_can_be_deactivated_and_reactivated(update_charge, audit_log):
    await update_charge.execute(UpdateExtraChargeCommand(2, ACTOR, is_active=False))
    await update_charge.execute(UpdateExtraChargeCommand(2, ACTOR, is_active=True))

    assert [entry.action for entry in audit_log.entries] == [
        "extra_charge_deactivated",
        "extra_charge_reactivated",
    ]


async def test_a_system_charge_that_is_already_inactive_can_be_reactivated(update_charge, charges):
    charges.seed(ExtraCharge(1, "Salida tardía", Decimal("200.00"), "late_checkout", False))

    updated = await update_charge.execute(UpdateExtraChargeCommand(1, ACTOR, is_active=True))

    assert updated.is_active


async def test_sending_the_same_values_writes_and_audits_nothing(update_charge, charges, audit_log):
    await update_charge.execute(
        UpdateExtraChargeCommand(2, ACTOR, name=" Mascota ", suggested_amount=Decimal("100"))
    )

    assert charges.writes == 0
    assert audit_log.entries == []


async def test_editing_to_the_name_of_another_charge_is_a_conflict(update_charge):
    with pytest.raises(ConflictError) as error:
        await update_charge.execute(UpdateExtraChargeCommand(2, ACTOR, name="salida TARDÍA"))

    assert error.value.code == "extra_charge_name_unavailable"


async def test_an_unknown_charge_is_not_found(update_charge):
    with pytest.raises(ResourceNotFoundError):
        await update_charge.execute(UpdateExtraChargeCommand(99, ACTOR, name="X"))


# --- List ---


async def test_listing_hides_the_inactive_charges_by_default(charges):
    charges.seed(ExtraCharge(3, "Antiguo", Decimal(0), None, False))

    active = await ListExtraCharges(charges).execute()
    everything = await ListExtraCharges(charges).execute(include_inactive=True)

    assert [charge.name for charge in active] == ["Mascota", "Salida tardía"]
    assert [charge.name for charge in everything] == ["Antiguo", "Mascota", "Salida tardía"]
