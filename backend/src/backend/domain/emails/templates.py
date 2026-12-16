"""Registry of the emails the system sends: subject, template, required and secret variables.

Template data is a flat JSON object of display-ready values (dates and amounts already formatted as
text). A *secret* variable (a password reset or account setup link) is needed to render the message
but must not stay in the database once the email is sent or has failed for good.

Hotel emails (`EmailType`, queued) are sent in the name of the hotel; platform emails
(`PlatformEmailType`, direct) are sent in the name of StaySync.
"""

from collections.abc import Callable, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

from backend.domain.enums import EmailType
from backend.domain.errors import MissingTemplateVariablesError

TemplateData = Mapping[str, Any]


class PlatformEmailType(StrEnum):
    """Emails of the StaySync team (not stored in `email_notifications`)."""

    PLATFORM_ACCOUNT_SETUP = "platform_account_setup"
    PLATFORM_PASSWORD_RESET = "platform_password_reset"


@dataclass(frozen=True, slots=True)
class EmailTemplateSpec:
    template_name: str  # folder and file name without extension, e.g. "hotel/password_reset"
    subject: Callable[[TemplateData], str]
    required_variables: frozenset[str]
    secret_variables: frozenset[str] = field(default_factory=frozenset)

    def __post_init__(self) -> None:
        if not self.secret_variables <= self.required_variables:
            raise ValueError("Every secret variable must also be a required variable.")

    def validate(self, data: TemplateData) -> None:
        missing = frozenset(
            name for name in self.required_variables if data.get(name) in (None, "")
        )
        if missing:
            raise MissingTemplateVariablesError(self.template_name, missing)

    def without_secrets(self, data: TemplateData) -> dict[str, Any]:
        return {key: value for key, value in data.items() if key not in self.secret_variables}


# What every message about the stay of a reservation carries (built by `GuestNotifier`).
_STAY_VARIABLES = (
    "guest_name",
    "folio",
    "check_in_date",
    "check_out_date",
    "location_name",
    "rooms",
)
_ACCOUNT_VARIABLES = ("total", "amount_paid", "balance_due", "check_in_time", "check_out_time")


def _spec(
    template_name: str,
    subject: Callable[[TemplateData], str],
    required: tuple[str, ...],
    secret: tuple[str, ...] = (),
) -> EmailTemplateSpec:
    return EmailTemplateSpec(template_name, subject, frozenset(required), frozenset(secret))


HOTEL_EMAIL_TEMPLATES: Mapping[EmailType, EmailTemplateSpec] = {
    EmailType.RESERVATION_CONFIRMED: _spec(
        "hotel/reservation_confirmed",
        lambda data: f"Reservación confirmada · {data['folio']}",
        (*_STAY_VARIABLES, *_ACCOUNT_VARIABLES),
    ),
    EmailType.ARRIVAL_REMINDER: _spec(
        "hotel/arrival_reminder",
        lambda data: f"Te esperamos mañana · {data['folio']}",
        ("guest_name", "folio", "check_in_date", "location_name"),
    ),
    EmailType.RESERVATION_CHANGED: _spec(
        "hotel/reservation_changed",
        lambda data: f"Cambios en tu reservación · {data['folio']}",
        (*_STAY_VARIABLES, *_ACCOUNT_VARIABLES, "change_summary"),
    ),
    EmailType.RESERVATION_RESCHEDULED: _spec(
        "hotel/reservation_rescheduled",
        lambda data: f"Tu reservación cambió de fecha · {data['folio']}",
        (
            *_STAY_VARIABLES,
            *_ACCOUNT_VARIABLES,
            "previous_check_in_date",
            "previous_check_out_date",
        ),
    ),
    EmailType.RESERVATION_CANCELLED: _spec(
        "hotel/reservation_cancelled",
        lambda data: f"Reservación cancelada · {data['folio']}",
        _STAY_VARIABLES,
    ),
    EmailType.PAYMENT_RECEIPT: _spec(
        "hotel/payment_receipt",
        lambda data: f"Comprobante de pago · {data['folio']}",
        (
            "guest_name",
            "folio",
            "receipt_number",
            "hotel_name",
            "location_name",
            "paid_at",
            "payment_concept",
            "lines",
            "amount",
            "change",
            "remaining_balance",
        ),
    ),
    EmailType.PASSWORD_RESET: _spec(
        "hotel/password_reset",
        lambda data: "Restablece tu contraseña",
        ("full_name", "reset_link", "expires_in_minutes"),
        secret=("reset_link",),
    ),
    EmailType.ACCOUNT_SETUP: _spec(
        "hotel/account_setup",
        lambda data: "Activa tu cuenta de StaySync",
        ("full_name", "role_name", "setup_link", "expires_in_hours"),
        secret=("setup_link",),
    ),
    EmailType.PASSWORD_CHANGED: _spec(
        "hotel/password_changed",
        lambda data: "Tu contraseña fue cambiada",
        ("full_name", "changed_at"),
    ),
}

PLATFORM_EMAIL_TEMPLATES: Mapping[PlatformEmailType, EmailTemplateSpec] = {
    PlatformEmailType.PLATFORM_ACCOUNT_SETUP: _spec(
        "platform/account_setup",
        lambda data: "Activa tu cuenta del panel de StaySync",
        ("full_name", "role_name", "setup_link", "expires_in_hours"),
        secret=("setup_link",),
    ),
    PlatformEmailType.PLATFORM_PASSWORD_RESET: _spec(
        "platform/password_reset",
        lambda data: "Restablece tu contraseña del panel de StaySync",
        ("full_name", "reset_link", "expires_in_minutes"),
        secret=("reset_link",),
    ),
}
