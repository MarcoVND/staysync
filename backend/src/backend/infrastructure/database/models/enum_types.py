from backend.domain.enums import (
    AuthTokenPurpose,
    CancellationType,
    CleaningTaskStatus,
    EmailStatus,
    EmailType,
    HotelStatus,
    IdDocumentType,
    LoginScope,
    MaintenanceStatus,
    PaymentConcept,
    PaymentMethod,
    PlatformRole,
    ReservationSource,
    ReservationStatus,
    RoomCategory,
    RoomStatus,
    StaffNotificationType,
    ValidityUnit,
)
from backend.domain.users import UserRole
from backend.infrastructure.database.models.mixins import postgres_enum

PlatformRoleType = postgres_enum(PlatformRole, "platform_role")
HotelStatusType = postgres_enum(HotelStatus, "hotel_status")
UserRoleType = postgres_enum(UserRole, "user_role")
AuthTokenPurposeType = postgres_enum(AuthTokenPurpose, "auth_token_purpose")
RoomCategoryType = postgres_enum(RoomCategory, "room_category")
RoomStatusType = postgres_enum(RoomStatus, "room_status")
ValidityUnitType = postgres_enum(ValidityUnit, "validity_unit")
ReservationStatusType = postgres_enum(ReservationStatus, "reservation_status")
CancellationTypeType = postgres_enum(CancellationType, "cancellation_type")
ReservationSourceType = postgres_enum(ReservationSource, "reservation_source")
IdDocumentTypeType = postgres_enum(IdDocumentType, "id_document_type")
PaymentConceptType = postgres_enum(PaymentConcept, "payment_concept")
PaymentMethodType = postgres_enum(PaymentMethod, "payment_method")
CleaningTaskStatusType = postgres_enum(CleaningTaskStatus, "cleaning_task_status")
MaintenanceStatusType = postgres_enum(MaintenanceStatus, "maintenance_status")
EmailTypeType = postgres_enum(EmailType, "email_type")
EmailStatusType = postgres_enum(EmailStatus, "email_status")
StaffNotificationTypeType = postgres_enum(StaffNotificationType, "staff_notification_type")
LoginScopeType = postgres_enum(LoginScope, "login_scope")

# Enum types of migration 0001 (`login_scope` was added later by 0002_login_attempts).
ALL_ENUM_TYPES = (
    PlatformRoleType, HotelStatusType, UserRoleType, AuthTokenPurposeType, RoomCategoryType,
    RoomStatusType, ValidityUnitType, ReservationStatusType, CancellationTypeType,
    ReservationSourceType, IdDocumentTypeType, PaymentConceptType, PaymentMethodType,
    CleaningTaskStatusType, MaintenanceStatusType, EmailTypeType, EmailStatusType,
    StaffNotificationTypeType,
)  # fmt: skip
