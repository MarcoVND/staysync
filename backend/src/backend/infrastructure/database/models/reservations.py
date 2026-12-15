"""Guests, reservations and everything that happens during a stay."""

from datetime import date
from decimal import Decimal

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    UniqueConstraint,
    text,
)
from sqlalchemy.dialects.postgresql import ExcludeConstraint
from sqlalchemy.orm import Mapped, mapped_column

from backend.domain.enums import (
    CancellationType,
    IdDocumentType,
    ReservationSource,
    ReservationStatus,
)
from backend.infrastructure.database.base import Base
from backend.infrastructure.database.models.enum_types import (
    CancellationTypeType,
    IdDocumentTypeType,
    ReservationSourceType,
    ReservationStatusType,
)
from backend.infrastructure.database.models.mixins import (
    BigId,
    CreatedAt,
    HotelScopedMixin,
    Money,
    PrimaryKey,
    Timestamp,
    TimestampsMixin,
    tenant_foreign_key,
    tenant_unique,
)


class GuestModel(HotelScopedMixin, TimestampsMixin, Base):
    __tablename__ = "guests"
    __table_args__ = (
        tenant_unique(),
        Index("ix_guests_full_name", "full_name"),
        Index("ix_guests_phone", "phone"),
    )

    id: Mapped[PrimaryKey]
    full_name: Mapped[str] = mapped_column(String(150))
    phone: Mapped[str] = mapped_column(String(30))
    email: Mapped[str | None] = mapped_column(String(160))
    origin: Mapped[str | None] = mapped_column(String(120))
    notes: Mapped[str | None] = mapped_column(Text)


class ReservationModel(HotelScopedMixin, TimestampsMixin, Base):
    __tablename__ = "reservations"
    __table_args__ = (
        tenant_unique(),
        UniqueConstraint("hotel_id", "folio"),
        tenant_foreign_key("guest_id", "guests"),
        tenant_foreign_key("created_by", "users"),
        CheckConstraint(
            "(status = 'cancelled') = (cancellation_type IS NOT NULL)",
            name="cancellation_type_matches_status",
        ),
        CheckConstraint(
            "(id_document_type IS NULL) = (id_document_number IS NULL)",
            name="id_document_complete",
        ),
        CheckConstraint(
            "actual_check_out_at >= actual_check_in_at", name="check_out_after_check_in"
        ),
        CheckConstraint("deposit_percentage BETWEEN 0 AND 100", name="deposit_percentage_range"),
    )

    id: Mapped[PrimaryKey]
    folio: Mapped[str] = mapped_column(String(20))
    guest_id: Mapped[BigId]
    status: Mapped[ReservationStatus] = mapped_column(
        ReservationStatusType, server_default=text("'pending_deposit'")
    )
    source: Mapped[ReservationSource | None] = mapped_column(ReservationSourceType)
    deposit_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2))
    hold_expires_at: Mapped[Timestamp | None]
    confirmed_at: Mapped[Timestamp | None]
    actual_check_in_at: Mapped[Timestamp | None]
    id_document_type: Mapped[IdDocumentType | None] = mapped_column(IdDocumentTypeType)
    id_document_number: Mapped[str | None] = mapped_column(String(40))
    actual_check_out_at: Mapped[Timestamp | None]
    cancellation_type: Mapped[CancellationType | None] = mapped_column(CancellationTypeType)
    cancelled_at: Mapped[Timestamp | None]
    notes: Mapped[str | None] = mapped_column(Text)
    created_by: Mapped[BigId]


class ReservationRoomModel(HotelScopedMixin, TimestampsMixin, Base):
    __tablename__ = "reservation_rooms"
    __table_args__ = (
        tenant_unique(),
        tenant_foreign_key("reservation_id", "reservations", ondelete="CASCADE"),
        tenant_foreign_key("room_id", "rooms"),
        CheckConstraint("check_out_date > check_in_date", name="check_out_after_check_in"),
        CheckConstraint("guests_count >= 1", name="guests_count_min"),
        # No double booking: a room cannot have two overlapping active date ranges.
        # `room_id` is unique across the whole database, so `hotel_id` is not needed here.
        ExcludeConstraint(
            ("room_id", "="),
            (text("daterange(check_in_date, check_out_date, '[)')"), "&&"),
            where=text("released_at IS NULL"),
            using="gist",
            name="reservation_rooms_no_overlap",
        ),
        Index("ix_reservation_rooms_reservation_id", "reservation_id"),
    )

    id: Mapped[PrimaryKey]
    reservation_id: Mapped[BigId]
    room_id: Mapped[BigId]
    check_in_date: Mapped[date] = mapped_column(Date)
    check_out_date: Mapped[date] = mapped_column(Date)
    guests_count: Mapped[int] = mapped_column(SmallInteger)
    released_at: Mapped[Timestamp | None]


class ReservationRoomNightModel(HotelScopedMixin, Base):
    __tablename__ = "reservation_room_nights"
    __table_args__ = (
        tenant_foreign_key("reservation_room_id", "reservation_rooms", ondelete="CASCADE"),
        tenant_foreign_key("season_id", "seasons"),
        UniqueConstraint("reservation_room_id", "night_date"),
        CheckConstraint("room_rate >= 0", name="room_rate_non_negative"),
        CheckConstraint("extra_persons >= 0", name="extra_persons_non_negative"),
        CheckConstraint("extra_person_rate >= 0", name="extra_person_rate_non_negative"),
    )

    id: Mapped[PrimaryKey]
    reservation_room_id: Mapped[BigId]
    night_date: Mapped[date] = mapped_column(Date)
    season_id: Mapped[BigId | None]
    room_rate: Mapped[Money]
    extra_persons: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    extra_person_rate: Mapped[Money] = mapped_column(server_default=text("0"))


class ReservationStatusHistoryModel(HotelScopedMixin, Base):
    __tablename__ = "reservation_status_history"
    __table_args__ = (
        tenant_foreign_key("reservation_id", "reservations", ondelete="CASCADE"),
        tenant_foreign_key("changed_by", "users"),
        Index("ix_reservation_status_history_reservation_id", "reservation_id"),
    )

    id: Mapped[PrimaryKey]
    reservation_id: Mapped[BigId]
    from_status: Mapped[ReservationStatus | None] = mapped_column(ReservationStatusType)
    to_status: Mapped[ReservationStatus] = mapped_column(ReservationStatusType)
    is_rollback: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    reason: Mapped[str | None] = mapped_column(String(255))
    changed_by: Mapped[BigId | None]
    changed_at: Mapped[CreatedAt]


class ReservationChargeModel(HotelScopedMixin, Base):
    __tablename__ = "reservation_charges"
    __table_args__ = (
        tenant_foreign_key("reservation_id", "reservations", ondelete="CASCADE"),
        tenant_foreign_key("reservation_room_id", "reservation_rooms"),
        tenant_foreign_key("extra_charge_type_id", "extra_charge_types"),
        tenant_foreign_key("created_by", "users"),
        CheckConstraint("quantity > 0", name="quantity_positive"),
        CheckConstraint("unit_amount >= 0", name="unit_amount_non_negative"),
        CheckConstraint(
            "extra_charge_type_id IS NOT NULL OR description IS NOT NULL",
            name="free_charge_requires_description",
        ),
        Index("ix_reservation_charges_reservation_id", "reservation_id"),
    )

    id: Mapped[PrimaryKey]
    reservation_id: Mapped[BigId]
    reservation_room_id: Mapped[BigId | None]
    extra_charge_type_id: Mapped[BigId | None]
    description: Mapped[str | None] = mapped_column(String(255))
    quantity: Mapped[int] = mapped_column(SmallInteger, server_default=text("1"))
    unit_amount: Mapped[Money]
    created_by: Mapped[BigId]
    created_at: Mapped[CreatedAt]
