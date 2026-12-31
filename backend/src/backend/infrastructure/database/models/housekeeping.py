"""Cleaning tasks and maintenance reports."""

from sqlalchemy import Boolean, CheckConstraint, Index, String, Text, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.domain.enums import CleaningTaskStatus, MaintenanceStatus
from backend.infrastructure.database.base import Base
from backend.infrastructure.database.models.enum_types import (
    CleaningTaskStatusType,
    MaintenanceStatusType,
)
from backend.infrastructure.database.models.mixins import (
    BigId,
    CreatedAt,
    HotelScopedMixin,
    PrimaryKey,
    Timestamp,
    tenant_foreign_key,
    tenant_unique,
)


class CleaningTaskModel(HotelScopedMixin, Base):
    __tablename__ = "cleaning_tasks"
    __table_args__ = (
        tenant_unique(),
        tenant_foreign_key("room_id", "rooms"),
        tenant_foreign_key("reservation_room_id", "reservation_rooms"),
        tenant_foreign_key("assigned_to", "users"),
        tenant_foreign_key("assigned_by", "users"),
        CheckConstraint(
            "status IN ('pending', 'cancelled') OR assigned_to IS NOT NULL",
            name="assignee_required",
        ),
        CheckConstraint("finished_at >= started_at", name="finish_after_start"),
        # A single open task per room: once someone takes it, it is no longer available to others.
        Index(
            "cleaning_tasks_one_open_per_room",
            "room_id",
            unique=True,
            postgresql_where=text("status IN ('pending', 'assigned', 'in_progress')"),
        ),
    )

    id: Mapped[PrimaryKey]
    room_id: Mapped[BigId]
    reservation_room_id: Mapped[BigId | None]
    status: Mapped[CleaningTaskStatus] = mapped_column(
        CleaningTaskStatusType, server_default=text("'pending'")
    )
    assigned_to: Mapped[BigId | None]
    assigned_by: Mapped[BigId | None]
    assigned_at: Mapped[Timestamp | None]
    started_at: Mapped[Timestamp | None]
    finished_at: Mapped[Timestamp | None]
    created_at: Mapped[CreatedAt]


class MaintenanceReportModel(HotelScopedMixin, Base):
    __tablename__ = "maintenance_reports"
    __table_args__ = (
        tenant_unique(),
        tenant_foreign_key("room_id", "rooms"),
        tenant_foreign_key("reported_by", "users"),
        tenant_foreign_key("closed_by", "users"),
        CheckConstraint(
            "(status = 'closed') = (closed_at IS NOT NULL)", name="closed_at_matches_status"
        ),
        Index("ix_maintenance_reports_room_id", "room_id"),
    )

    id: Mapped[PrimaryKey]
    room_id: Mapped[BigId]
    reported_by: Mapped[BigId]
    description: Mapped[str] = mapped_column(Text)
    photo_path: Mapped[str | None] = mapped_column(String(255))
    blocks_room: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    status: Mapped[MaintenanceStatus] = mapped_column(
        MaintenanceStatusType, server_default=text("'open'")
    )
    resolution_notes: Mapped[str | None] = mapped_column(Text)
    closed_by: Mapped[BigId | None]
    closed_at: Mapped[Timestamp | None]
    created_at: Mapped[CreatedAt]
