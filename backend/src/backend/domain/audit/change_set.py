"""Computes what an audit entry stores: only the fields that changed, JSON-safe and without secrets."""

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import date, datetime
from decimal import Decimal
from enum import Enum
from typing import Any
from uuid import UUID

# A key that is, or contains, one of these (case-insensitive) is never stored. "hash" also covers
# `password_hash`; they are listed to make the rule explicit.
SENSITIVE_KEY_FRAGMENTS = ("password", "password_hash", "hash", "token", "secret", "totp")

JsonValue = Any


@dataclass(frozen=True, slots=True)
class ChangeSet:
    """Values before and after an operation; `None` when there is no such side (create / delete)."""

    old_values: dict[str, JsonValue] | None
    new_values: dict[str, JsonValue] | None


def is_sensitive_key(key: str) -> bool:
    lowered = key.lower()
    return any(fragment in lowered for fragment in SENSITIVE_KEY_FRAGMENTS)


def to_json_safe(value: object) -> JsonValue:
    """Serialize to JSON types and drop sensitive keys at any nesting level."""
    if isinstance(value, Mapping):
        return {
            str(key): to_json_safe(item)
            for key, item in value.items()
            if not is_sensitive_key(str(key))
        }
    if isinstance(value, list | tuple | set | frozenset):
        return [to_json_safe(item) for item in value]
    if isinstance(value, Enum):
        return to_json_safe(value.value)
    if isinstance(value, datetime | date):
        return value.isoformat()
    if isinstance(value, Decimal | UUID):
        return str(value)
    if value is None or isinstance(value, str | int | float | bool):
        return value
    return str(value)


def compute_change_set(
    old_values: Mapping[str, object] | None, new_values: Mapping[str, object] | None
) -> ChangeSet:
    """Keep only the keys whose value changed.

    No old values (create): all new values. No new values (delete): all old values. Otherwise only
    the changed keys appear, on both sides (a key added or removed counts as changed).
    """
    safe_old = to_json_safe(old_values) if old_values is not None else None
    safe_new = to_json_safe(new_values) if new_values is not None else None
    if safe_old is None or safe_new is None:
        return ChangeSet(safe_old, safe_new)

    changed_keys = [
        key
        for key in {*safe_old, *safe_new}
        if safe_old.get(key, _MISSING) != safe_new.get(key, _MISSING)
    ]
    return ChangeSet(
        {key: safe_old[key] for key in changed_keys if key in safe_old},
        {key: safe_new[key] for key in changed_keys if key in safe_new},
    )


_MISSING = object()
