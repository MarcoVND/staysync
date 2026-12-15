import re
from dataclasses import dataclass
from datetime import datetime
from enum import Enum, StrEnum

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


# Actions of the audit log that change a user; the latest of them is the "last modification".
USER_MODIFICATION_ACTIONS = ("user_updated", "user_deactivated", "user_reactivated")


class Unset(Enum):
    """Marks a field the caller did not send in a partial update (`None` is a real value for a location)."""

    UNSET = "unset"


UNSET = Unset.UNSET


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

    def editable_values(self) -> UserUpdate:
        return UserUpdate(self.full_name, self.email, self.role, self.location_id)

    @property
    def pending_activation(self) -> bool:
        """No password yet: the user has not opened the link of their invitation."""
        return self.password_hash is None


@dataclass(frozen=True, slots=True)
class UserUpdate:
    """The final values of the editable fields of a user."""

    full_name: str
    email: str
    role: UserRole
    location_id: int | None

    def as_audited_fields(self) -> dict[str, object]:
        """The values as the audit log stores them (it keeps only the fields that change)."""
        return {
            "full_name": self.full_name,
            "email": self.email,
            "role": self.role,
            "location_id": self.location_id,
        }


@dataclass(frozen=True, slots=True)
class UserModification:
    """Who changed a user last, and when. `modified_by_name` is None if the actor is not a hotel user."""

    modified_by_id: int | None
    modified_by_name: str | None
    modified_at: datetime


@dataclass(frozen=True, slots=True)
class UserDetail:
    user: User
    last_modification: UserModification | None
