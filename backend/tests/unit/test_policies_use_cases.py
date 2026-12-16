"""HU-11 without a database: the rules of the policies and what saving them records."""

from dataclasses import replace
from datetime import time
from decimal import Decimal

import pytest

from backend.application.policies import (
    GetPolicies,
    PolicyFieldRules,
    UpdatePolicies,
    UpdatePoliciesCommand,
)
from backend.domain.audit import AuditActor
from backend.domain.enums import ValidityUnit
from backend.domain.errors import FieldValidationError
from tests.unit.fakes import RecordingAuditLog
from tests.unit.policy_fakes import DEFAULT_POLICIES, InMemoryHotelPoliciesRepository

ACTOR = AuditActor.hotel_user(7)


def values(**overrides: object):
    return replace(DEFAULT_POLICIES, **overrides)  # type: ignore[arg-type]


@pytest.fixture
def policies() -> InMemoryHotelPoliciesRepository:
    return InMemoryHotelPoliciesRepository()


@pytest.fixture
def audit_log() -> RecordingAuditLog:
    return RecordingAuditLog()


@pytest.fixture
def update_policies(policies, audit_log) -> UpdatePolicies:
    return UpdatePolicies(policies, audit_log)


# --- Field rules ---


@pytest.mark.parametrize("percentage", ["0", "0.00", "50", "33.33", "100"])
def test_a_deposit_from_0_to_100_is_valid(percentage: str):
    validated = PolicyFieldRules.validated(values(deposit_percentage=Decimal(percentage)))

    assert validated.deposit_percentage == Decimal(percentage).quantize(Decimal("0.01"))


@pytest.mark.parametrize("percentage", ["-0.01", "100.01", "101", "-5", "NaN", "Infinity"])
def test_a_deposit_outside_0_to_100_is_refused(percentage: str):
    with pytest.raises(FieldValidationError) as error:
        PolicyFieldRules.validated(values(deposit_percentage=Decimal(percentage)))

    assert error.value.field == "deposit_percentage"
    assert error.value.message == "El anticipo debe estar entre 0 y 100 por ciento"


def test_a_deposit_with_more_than_two_decimals_is_refused():
    with pytest.raises(FieldValidationError) as error:
        PolicyFieldRules.validated(values(deposit_percentage=Decimal("33.333")))

    assert (error.value.field, error.value.message) == (
        "deposit_percentage",
        "Usa máximo 2 decimales",
    )


@pytest.mark.parametrize("hours", [0, -1, 8761])
def test_the_hold_time_must_be_above_zero_hours(hours: int):
    with pytest.raises(FieldValidationError) as error:
        PolicyFieldRules.validated(values(hold_hours=hours))

    assert error.value.field == "hold_hours"


@pytest.mark.parametrize("amount", [0, -3, 1000])
def test_the_reschedule_validity_must_be_above_zero(amount: int):
    with pytest.raises(FieldValidationError) as error:
        PolicyFieldRules.validated(values(reschedule_validity_value=amount))

    assert error.value.field == "reschedule_validity_value"


@pytest.mark.parametrize(
    "zone", ["America/Mexico_City", "America/Cancun", "UTC", "Europe/Madrid", " America/Tijuana "]
)
def test_a_real_iana_time_zone_is_valid(zone: str):
    assert PolicyFieldRules.validated(values(timezone=zone)).timezone == zone.strip()


@pytest.mark.parametrize(
    "zone",
    [
        "",
        "   ",
        "Mexico",
        "America/Nowhere",
        "../etc/passwd",
        "x" * 51,
        "America/Mexico_City/../UTC",
    ],
)
def test_an_invalid_time_zone_is_refused(zone: str):
    with pytest.raises(FieldValidationError) as error:
        PolicyFieldRules.validated(values(timezone=zone))

    assert error.value.field == "timezone"
    assert "zona horaria válida" in error.value.message


def test_the_times_lose_their_seconds():
    validated = PolicyFieldRules.validated(
        values(check_in_time=time(14, 30, 45), check_out_time=time(11, 0, 1))
    )

    assert (validated.check_in_time, validated.check_out_time) == (time(14, 30), time(11, 0))


# --- Saving ---


async def test_reading_the_policies_returns_the_defaults_of_a_new_hotel(policies):
    found = await GetPolicies(policies).execute()

    assert found.values == DEFAULT_POLICIES
    assert found.updated_by_id is None


async def test_saving_records_who_changed_them_and_audits_only_the_changed_fields(
    update_policies, policies, audit_log
):
    saved = await update_policies.execute(
        UpdatePoliciesCommand(
            values(deposit_percentage=Decimal("30"), timezone="America/Cancun"), ACTOR
        )
    )

    assert (saved.updated_by_id, saved.updated_by_name) == (7, "Ana López")
    assert saved.values.deposit_percentage == Decimal("30.00")
    [entry] = audit_log.entries
    assert (entry.action, entry.entity_type, entry.entity_id) == (
        "policies_updated",
        "hotel_settings",
        1,
    )
    assert entry.old_values == {"deposit_percentage": "50.00", "timezone": "America/Mexico_City"}
    assert entry.new_values == {"deposit_percentage": "30.00", "timezone": "America/Cancun"}


async def test_the_times_and_the_unit_are_audited_as_text(update_policies, audit_log):
    await update_policies.execute(
        UpdatePoliciesCommand(
            values(
                check_in_time=time(14, 0),
                reschedule_validity_unit=ValidityUnit.DAY,
                reschedule_validity_value=45,
            ),
            ACTOR,
        )
    )

    [entry] = audit_log.entries
    assert entry.old_values == {
        "check_in_time": "15:00",
        "reschedule_validity_unit": "month",
        "reschedule_validity_value": 3,
    }
    assert entry.new_values == {
        "check_in_time": "14:00",
        "reschedule_validity_unit": "day",
        "reschedule_validity_value": 45,
    }


async def test_sending_the_same_policies_writes_and_audits_nothing(
    update_policies, policies, audit_log
):
    saved = await update_policies.execute(UpdatePoliciesCommand(values(), ACTOR))

    assert policies.saves == 0
    assert audit_log.entries == []
    assert saved.updated_by_id is None  # «último cambio» stays as it was


async def test_a_refused_value_saves_and_audits_nothing(update_policies, policies, audit_log):
    with pytest.raises(FieldValidationError):
        await update_policies.execute(
            UpdatePoliciesCommand(values(deposit_percentage=Decimal(101)), ACTOR)
        )

    assert policies.saves == 0
    assert audit_log.entries == []
