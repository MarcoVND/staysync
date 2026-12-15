from datetime import UTC, date, datetime
from decimal import Decimal
from enum import StrEnum
from uuid import UUID

import pytest

from backend.domain.audit import AuditActor, AuditEntry, compute_change_set, is_sensitive_key


class Color(StrEnum):
    RED = "red"


def test_actor_is_exactly_one_of_hotel_user_platform_member_or_system():
    assert AuditActor.hotel_user(3).user_id == 3
    assert AuditActor.platform_member(4).platform_user_id == 4
    assert AuditActor.system().is_system
    assert not AuditActor.hotel_user(3).is_system


def test_actor_cannot_be_two_things_at_once():
    with pytest.raises(ValueError):
        AuditActor(user_id=1, platform_user_id=2)


def test_update_keeps_only_changed_fields_on_both_sides():
    change_set = compute_change_set(
        {"name": "Ana", "email": "a@x.mx", "is_active": True},
        {"name": "Ana", "email": "b@x.mx", "is_active": True},
    )

    assert change_set.old_values == {"email": "a@x.mx"}
    assert change_set.new_values == {"email": "b@x.mx"}


def test_deactivate_keeps_only_the_changed_flag():
    change_set = compute_change_set(
        {"full_name": "Ana", "is_active": True}, {"full_name": "Ana", "is_active": False}
    )

    assert change_set == compute_change_set({"is_active": True}, {"is_active": False})
    assert change_set.new_values == {"is_active": False}


def test_create_has_only_new_values_and_delete_only_old_values():
    assert compute_change_set(None, {"name": "Ana"}).old_values is None
    assert compute_change_set(None, {"name": "Ana"}).new_values == {"name": "Ana"}
    assert compute_change_set({"name": "Ana"}, None).new_values is None
    assert compute_change_set({"name": "Ana"}, None).old_values == {"name": "Ana"}


def test_added_and_removed_keys_count_as_changes():
    change_set = compute_change_set({"a": 1}, {"b": 2})

    assert change_set.old_values == {"a": 1}
    assert change_set.new_values == {"b": 2}


def test_no_changes_gives_empty_dicts():
    change_set = compute_change_set({"a": 1}, {"a": 1})

    assert change_set.old_values == {}
    assert change_set.new_values == {}


def test_values_are_serialized_to_json_safe_types():
    uuid = UUID("12345678-1234-5678-1234-567812345678")
    change_set = compute_change_set(
        None,
        {
            "price": Decimal("10.50"),
            "day": date(2026, 1, 2),
            "at": datetime(2026, 1, 2, 3, 4, tzinfo=UTC),
            "color": Color.RED,
            "id": uuid,
            "tags": (Color.RED, Decimal("1")),
            "nothing": None,
        },
    )

    assert change_set.new_values == {
        "price": "10.50",
        "day": "2026-01-02",
        "at": "2026-01-02T03:04:00+00:00",
        "color": "red",
        "id": str(uuid),
        "tags": ["red", "1"],
        "nothing": None,
    }


@pytest.mark.parametrize(
    "key",
    ["password", "PASSWORD", "password_hash", "hash", "refresh_token_hash", "token", "AuthToken",
     "client_secret", "totp", "totp_secret", "new_password"],
)  # fmt: skip
def test_sensitive_keys_are_detected_case_insensitively(key: str):
    assert is_sensitive_key(key)


def test_regular_keys_are_not_sensitive():
    assert not any(is_sensitive_key(key) for key in ("full_name", "email", "role", "is_active"))


def test_sensitive_keys_are_dropped_at_any_nesting_level():
    change_set = compute_change_set(
        {"email": "a@x.mx", "password_hash": "old"},
        {
            "email": "b@x.mx",
            "password_hash": "new",
            "profile": {"Password": "p", "city": "CDMX", "nested": [{"api_TOKEN": "t", "ok": 1}]},
        },
    )

    assert change_set.old_values == {"email": "a@x.mx"}
    assert change_set.new_values == {
        "email": "b@x.mx",
        "profile": {"city": "CDMX", "nested": [{"ok": 1}]},
    }
    assert "password" not in repr(change_set).lower()


def test_changes_only_in_sensitive_fields_are_not_reported():
    change_set = compute_change_set({"password_hash": "a"}, {"password_hash": "b"})

    assert change_set.old_values == {}
    assert change_set.new_values == {}


def test_entry_of_change_applies_the_change_set():
    entry = AuditEntry.of_change(
        actor=AuditActor.system(),
        action="update",
        entity_type="user",
        entity_id=1,
        old_values={"role": Color.RED, "password": "x"},
        new_values={"role": "blue", "password": "y"},
        ip_address="10.0.0.1",
    )

    assert entry.old_values == {"role": "red"}
    assert entry.new_values == {"role": "blue"}
    assert entry.ip_address == "10.0.0.1"
