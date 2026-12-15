"""Outgoing e-mails and in-app notifications for the staff."""

from sqlalchemy import CheckConstraint, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.domain.enums import EmailStatus, EmailType, StaffNotificationType
from backend.infrastructure.database.base import Base
from backend.infrastructure.database.models.enum_types import (
    EmailStatusType,
    EmailTypeType,
    StaffNotificationTypeType,
)
from backend.infrastructure.database.models.mixins import (
    BigId,
    CreatedAt,
    HotelScopedMixin,
    PrimaryKey,
    Timestamp,
    tenant_foreign_key,
)


class EmailNotificationModel(HotelScopedMixin, Base):
    __tablename__ = "email_notifications"
    __table_args__ = (
        tenant_foreign_key("reservation_id", "reservations"),
        tenant_foreign_key("payment_id", "payments"),
        tenant_foreign_key("user_id", "users"),
        CheckConstraint("status <> 'sent' OR sent_at IS NOT NULL", name="sent_requires_sent_at"),
        Index("ix_email_notifications_reservation_id", "reservation_id"),
    )

    id: Mapped[PrimaryKey]
    type: Mapped[EmailType] = mapped_column(EmailTypeType)
    recipient_email: Mapped[str] = mapped_column(String(160))
    reservation_id: Mapped[BigId | None]
    payment_id: Mapped[BigId | None]
    user_id: Mapped[BigId | None]
    status: Mapped[EmailStatus] = mapped_column(EmailStatusType, server_default=text("'queued'"))
    scheduled_for: Mapped[Timestamp | None]
    provider_message_id: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(Text)
    sent_at: Mapped[Timestamp | None]
    created_at: Mapped[CreatedAt]


class StaffNotificationModel(HotelScopedMixin, Base):
    __tablename__ = "staff_notifications"
    __table_args__ = (
        tenant_foreign_key("user_id", "users"),
        tenant_foreign_key("room_id", "rooms"),
        tenant_foreign_key("cleaning_task_id", "cleaning_tasks"),
        Index("ix_staff_notifications_user_id", "user_id"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[BigId]
    type: Mapped[StaffNotificationType] = mapped_column(StaffNotificationTypeType)
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str | None] = mapped_column(String(255))
    room_id: Mapped[BigId | None]
    cleaning_task_id: Mapped[BigId | None]
    push_sent_at: Mapped[Timestamp | None]
    read_at: Mapped[Timestamp | None]
    created_at: Mapped[CreatedAt]
