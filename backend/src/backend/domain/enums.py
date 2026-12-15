"""Closed sets of values shared by the whole system.

Each enum mirrors a PostgreSQL enum type of docs/bdarchitecture.md (`user_role` lives in
`backend.domain.users`). The member values are exactly what the database stores.
"""

from enum import StrEnum


class PlatformRole(StrEnum):
    SUPER_ADMIN = "super_admin"
    SUPPORT = "support"


class HotelStatus(StrEnum):
    TRIAL = "trial"
    ACTIVE = "active"
    SUSPENDED = "suspended"
    CANCELLED = "cancelled"

    @property
    def allows_login(self) -> bool:
        return self in {HotelStatus.TRIAL, HotelStatus.ACTIVE}


class AuthTokenPurpose(StrEnum):
    PASSWORD_RESET = "password_reset"
    ACCOUNT_SETUP = "account_setup"


class RoomCategory(StrEnum):
    ROOM = "room"
    APARTMENT = "apartment"


class RoomStatus(StrEnum):
    AVAILABLE = "available"
    OCCUPIED = "occupied"
    DIRTY = "dirty"
    CLEANING = "cleaning"
    OUT_OF_SERVICE = "out_of_service"


class ValidityUnit(StrEnum):
    DAY = "day"
    MONTH = "month"


class ReservationStatus(StrEnum):
    PENDING_DEPOSIT = "pending_deposit"
    CONFIRMED = "confirmed"
    IN_HOUSE = "in_house"
    COMPLETED = "completed"
    CANCELLED = "cancelled"
    NO_SHOW = "no_show"


class CancellationType(StrEnum):
    HOLD_EXPIRED = "hold_expired"
    GUEST_REQUEST = "guest_request"


class ReservationSource(StrEnum):
    PHONE = "phone"
    MESSAGE = "message"
    WALK_IN = "walk_in"


class IdDocumentType(StrEnum):
    INE = "ine"
    PASSPORT = "passport"
    DRIVER_LICENSE = "driver_license"
    OTHER = "other"


class PaymentConcept(StrEnum):
    DEPOSIT = "deposit"
    BALANCE = "balance"
    SETTLEMENT = "settlement"


class PaymentMethod(StrEnum):
    CASH = "cash"
    TRANSFER = "transfer"
    CARD_TERMINAL = "card_terminal"


class CleaningTaskStatus(StrEnum):
    PENDING = "pending"
    ASSIGNED = "assigned"
    IN_PROGRESS = "in_progress"
    DONE = "done"
    CANCELLED = "cancelled"


class MaintenanceStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    CLOSED = "closed"


class EmailType(StrEnum):
    RESERVATION_CONFIRMED = "reservation_confirmed"
    ARRIVAL_REMINDER = "arrival_reminder"
    RESERVATION_CHANGED = "reservation_changed"
    RESERVATION_RESCHEDULED = "reservation_rescheduled"
    RESERVATION_CANCELLED = "reservation_cancelled"
    PAYMENT_RECEIPT = "payment_receipt"
    PASSWORD_RESET = "password_reset"
    ACCOUNT_SETUP = "account_setup"
    PASSWORD_CHANGED = "password_changed"


class EmailStatus(StrEnum):
    QUEUED = "queued"
    SENT = "sent"
    FAILED = "failed"


class StaffNotificationType(StrEnum):
    ROOM_DIRTY = "room_dirty"
    TASK_ASSIGNED = "task_assigned"
    MAINTENANCE_REPORTED = "maintenance_reported"


class LoginScope(StrEnum):
    """Which login a failed attempt belongs to: the hotels app or the StaySync admin panel."""

    HOTEL = "hotel"
    PLATFORM = "platform"
