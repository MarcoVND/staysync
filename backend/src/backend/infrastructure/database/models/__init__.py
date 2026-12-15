"""SQLAlchemy models: one module per functional area. Importing the package registers every table."""

from backend.infrastructure.database.models.access import (
    AuditLogModel,
    AuthTokenModel,
    PushSubscriptionModel,
    UserModel,
    UserSessionModel,
)
from backend.infrastructure.database.models.configuration import (
    ExtraChargeTypeModel,
    HotelSettingsModel,
    LocationModel,
    RoomModel,
    RoomTypeModel,
    SeasonModel,
    SeasonRateModel,
)
from backend.infrastructure.database.models.housekeeping import (
    CleaningTaskModel,
    MaintenanceReportModel,
)
from backend.infrastructure.database.models.notifications import (
    EmailNotificationModel,
    StaffNotificationModel,
)
from backend.infrastructure.database.models.payments import (
    CashShiftModel,
    PaymentLineModel,
    PaymentModel,
)
from backend.infrastructure.database.models.platform import (
    HotelModel,
    LoginAttemptModel,
    PlatformAuditLogModel,
    PlatformAuthTokenModel,
    PlatformSessionModel,
    PlatformUserModel,
)
from backend.infrastructure.database.models.reservations import (
    GuestModel,
    ReservationChargeModel,
    ReservationModel,
    ReservationRoomModel,
    ReservationRoomNightModel,
    ReservationStatusHistoryModel,
)

__all__ = [
    "AuditLogModel",
    "AuthTokenModel",
    "CashShiftModel",
    "CleaningTaskModel",
    "EmailNotificationModel",
    "ExtraChargeTypeModel",
    "GuestModel",
    "HotelModel",
    "HotelSettingsModel",
    "LocationModel",
    "LoginAttemptModel",
    "MaintenanceReportModel",
    "PaymentLineModel",
    "PaymentModel",
    "PlatformAuditLogModel",
    "PlatformAuthTokenModel",
    "PlatformSessionModel",
    "PlatformUserModel",
    "PushSubscriptionModel",
    "ReservationChargeModel",
    "ReservationModel",
    "ReservationRoomModel",
    "ReservationRoomNightModel",
    "ReservationStatusHistoryModel",
    "RoomModel",
    "RoomTypeModel",
    "SeasonModel",
    "SeasonRateModel",
    "StaffNotificationModel",
    "UserModel",
    "UserSessionModel",
]
