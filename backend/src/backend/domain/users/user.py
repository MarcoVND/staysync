import re
from dataclasses import dataclass
from datetime import datetime
from enum import StrEnum

MAX_FULL_NAME_LENGTH = 120  # column `users.full_name`
MAX_EMAIL_LENGTH = 160  # column `users.email`
MIN_PASSWORD_LENGTH = 10  # for every way of choosing a password (CLI, reset, activation)
_EMAIL_PATTERN = re.compile(r"^[^\s@<>\",;]+@[^\s@<>\",;]+\.[^\s@<>\",;]+$")


class UserRole(StrEnum):
    MANAGER = "manager"
    RECEPTIONIST = "receptionist"
    HOUSEKEEPING = "housekeeping"


# How each role is called in the emails the users receive.
ROLE_DISPLAY_NAMES: dict[UserRole, str] = {
    UserRole.MANAGER: "Gerente",
    UserRole.RECEPTIONIST: "Recepcionista",
    UserRole.HOUSEKEEPING: "Personal de limpieza",
}


class UserStatus(StrEnum):
    """Filter of the user list. `pending`: active but without a password yet (invitation not used)."""

    ACTIVE = "active"
    INACTIVE = "inactive"
    PENDING = "pending"


@dataclass(frozen=True, slots=True)
class UserFilters:
    role: UserRole | None = None
    status: UserStatus | None = None


def normalize_email(email: str) -> str:
    """Emails are stored and compared trimmed and in lower case."""
    return email.strip().lower()


def is_valid_email(normalized_email: str) -> bool:
    return len(normalized_email) <= MAX_EMAIL_LENGTH and bool(
        _EMAIL_PATTERN.fullmatch(normalized_email)
    )


@dataclass(frozen=True, slots=True)
class NewUser:
    full_name: str
    email: str
    password_hash: str | None
    role: UserRole
    location_id: int | None = None


@dataclass(frozen=True, slots=True)
class User:
    id: int
    hotel_id: int
    full_name: str
    email: str
    password_hash: str | None
    role: UserRole
    location_id: int | None
    is_active: bool
    last_login_at: datetime | None = None
    location_name: str | None = None

    @property
    def pending_activation(self) -> bool:
        """No password yet: the user has not opened the link of their invitation."""
        return self.password_hash is None
