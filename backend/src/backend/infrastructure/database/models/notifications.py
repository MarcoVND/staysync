"""Outgoing e-mails and in-app notifications for the staff."""

from typing import Any

from sqlalchemy import CheckConstraint, Index, SmallInteger, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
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
        CheckConstraint("attempt_count BETWEEN 0 AND 3", name="attempt_count_range"),
        Index("ix_email_notifications_reservation_id", "reservation_id"),
        # The queue of the worker: due emails of a hotel, oldest first.
        Index(
            "ix_email_notifications_due",
            "hotel_id",
            func.coalesce(text("next_attempt_at"), text("scheduled_for"), text("created_at")),
            postgresql_where=text("status = 'queued'"),
        ),
    )

    id: Mapped[PrimaryKey]
    type: Mapped[EmailType] = mapped_column(EmailTypeType)
    recipient_email: Mapped[str] = mapped_column(String(160))
    reservation_id: Mapped[BigId | None]
    payment_id: Mapped[BigId | None]
    user_id: Mapped[BigId | None]
    status: Mapped[EmailStatus] = mapped_column(EmailStatusType, server_default=text("'queued'"))
    scheduled_for: Mapped[Timestamp | None]
    attempt_count: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    next_attempt_at: Mapped[Timestamp | None]
    template_data: Mapped[dict[str, Any]] = mapped_column(JSONB, server_default=text("'{}'"))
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
        tenant_foreign_key("maintenance_report_id", "maintenance_reports"),
        Index("ix_staff_notifications_user_id", "user_id"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[BigId]
    type: Mapped[StaffNotificationType] = mapped_column(StaffNotificationTypeType)
    title: Mapped[str] = mapped_column(String(120))
    body: Mapped[str | None] = mapped_column(String(255))
    room_id: Mapped[BigId | None]
    cleaning_task_id: Mapped[BigId | None]
    maintenance_report_id: Mapped[BigId | None]
    push_sent_at: Mapped[Timestamp | None]
    read_at: Mapped[Timestamp | None]
    created_at: Mapped[CreatedAt]
