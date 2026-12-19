from datetime import UTC, datetime, timedelta

import pytest

from backend.domain.access import ROLE_ACCESS, Module
from backend.domain.sessions import Session
from backend.domain.users import UserRole, normalize_email

START = datetime(2026, 1, 1, 8, 0, tzinfo=UTC)
IDLE = timedelta(minutes=30)


def make_session(**overrides) -> Session:
    values = {
        "id": 1,
        "owner_id": 1,
        "refresh_token_hash": "h",
        "created_at": START,
        "last_activity_at": START,
        "expires_at": START + timedelta(hours=12),
    }
    return Session(**{**values, **overrides})


def test_session_is_active_right_after_creation():
    assert make_session().is_active_at(START, IDLE)


def test_session_is_active_just_before_idle_timeout():
    assert make_session().is_active_at(START + timedelta(minutes=29, seconds=59), IDLE)


def test_session_expires_after_30_minutes_idle():
    assert not make_session().is_active_at(START + timedelta(minutes=30), IDLE)


def test_activity_extends_the_idle_window():
    session = make_session(last_activity_at=START + timedelta(minutes=20))
    assert session.is_active_at(START + timedelta(minutes=40), IDLE)


def test_session_expires_at_absolute_limit_even_with_recent_activity():
    expires_at = START + timedelta(hours=12)
    session = make_session(last_activity_at=expires_at - timedelta(minutes=1))
    assert session.is_active_at(expires_at - timedelta(seconds=1), IDLE)
    assert not session.is_active_at(expires_at, IDLE)


def test_revoked_session_is_never_active():
    assert not make_session(revoked_at=START).is_active_at(START, IDLE)


def test_manager_access():
    access = ROLE_ACCESS[UserRole.MANAGER]
    assert access.home_module == Module.DASHBOARD
    assert set(access.modules) == set(Module)


def test_receptionist_access_excludes_reports_configuration_and_users():
    access = ROLE_ACCESS[UserRole.RECEPTIONIST]
    assert access.home_module == Module.DASHBOARD
    assert set(access.modules) == {
        Module.DASHBOARD,
        Module.RESERVATIONS,
        Module.FRONT_DESK,
        Module.CASH_REGISTER,
        Module.HOUSEKEEPING,
        Module.LOCATIONS,
        Module.ROOM_TYPES,
        Module.ROOMS,
        Module.SEASONS,
        Module.POLICIES,
        Module.EXTRA_CHARGES,
    }
    assert not access.allows(Module.REPORTS)
    assert not access.allows(Module.CONFIGURATION)
    assert not access.allows(Module.USERS)


def test_housekeeping_access_is_housekeeping_and_reading_the_locations_and_rooms():
    access = ROLE_ACCESS[UserRole.HOUSEKEEPING]
    assert access.home_module == Module.HOUSEKEEPING
    assert access.modules == (Module.HOUSEKEEPING, Module.LOCATIONS, Module.ROOMS)


def test_every_role_has_access_defined_and_home_is_allowed():
    for role in UserRole:
        assert ROLE_ACCESS[role].allows(ROLE_ACCESS[role].home_module)


def test_role_access_table_is_immutable():
    with pytest.raises(TypeError):
        ROLE_ACCESS[UserRole.MANAGER] = ROLE_ACCESS[UserRole.HOUSEKEEPING]  # type: ignore[index]


def test_normalize_email_trims_and_lowercases():
    assert normalize_email("  Ana@Hotel.MX ") == "ana@hotel.mx"
