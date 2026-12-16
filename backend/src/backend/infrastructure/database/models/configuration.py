"""Hotel configuration: locations, room types, rooms, rates, policies and extra charge catalog."""

from datetime import date, time
from decimal import Decimal

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    ForeignKey,
    Index,
    Numeric,
    SmallInteger,
    String,
    Text,
    Time,
    UniqueConstraint,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from backend.domain.enums import RoomCategory, RoomStatus, ValidityUnit
from backend.infrastructure.database.base import Base
from backend.infrastructure.database.models.enum_types import (
    RoomCategoryType,
    RoomStatusType,
    ValidityUnitType,
)
from backend.infrastructure.database.models.mixins import (
    HOTEL_ID_DEFAULT,
    BigId,
    HotelScopedMixin,
    Money,
    PrimaryKey,
    TimestampsMixin,
    UpdatedAt,
    tenant_foreign_key,
    tenant_unique,
)


class LocationModel(HotelScopedMixin, TimestampsMixin, Base):
    __tablename__ = "locations"
    __table_args__ = (
        tenant_unique(),
        # «Centro» and «centro» are the same name within a hotel.
        Index("locations_name_lower_uq", "hotel_id", text("lower(name)"), unique=True),
    )

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(80))
    address: Mapped[str] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class RoomTypeModel(HotelScopedMixin, TimestampsMixin, Base):
    __tablename__ = "room_types"
    __table_args__ = (
        tenant_unique(),
        # «Doble» and «doble» are the same name within a hotel.
        Index("room_types_name_lower_uq", "hotel_id", text("lower(name)"), unique=True),
        CheckConstraint("included_capacity >= 1", name="included_capacity_min"),
        CheckConstraint("max_capacity >= included_capacity", name="max_capacity_min"),
        CheckConstraint("base_price >= 0", name="base_price_non_negative"),
        CheckConstraint("extra_person_price >= 0", name="extra_person_price_non_negative"),
    )

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(80))
    category: Mapped[RoomCategory] = mapped_column(RoomCategoryType, server_default=text("'room'"))
    description: Mapped[str | None] = mapped_column(Text)
    included_capacity: Mapped[int] = mapped_column(SmallInteger)
    max_capacity: Mapped[int] = mapped_column(SmallInteger)
    base_price: Mapped[Money]
    extra_person_price: Mapped[Money] = mapped_column(server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class RoomModel(HotelScopedMixin, TimestampsMixin, Base):
    __tablename__ = "rooms"
    __table_args__ = (
        tenant_unique(),
        tenant_foreign_key("location_id", "locations"),
        tenant_foreign_key("room_type_id", "room_types"),
        # «101» and «101A» differ, «Suite» and «suite» do not: the code is unique per location.
        Index("rooms_code_lower_uq", "location_id", text("lower(code)"), unique=True),
    )

    id: Mapped[PrimaryKey]
    location_id: Mapped[BigId]
    room_type_id: Mapped[BigId]
    code: Mapped[str] = mapped_column(String(30))
    status: Mapped[RoomStatus] = mapped_column(RoomStatusType, server_default=text("'available'"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    notes: Mapped[str | None] = mapped_column(Text)


class SeasonModel(HotelScopedMixin, TimestampsMixin, Base):
    __tablename__ = "seasons"
    __table_args__ = (
        tenant_unique(),
        # «Semana Santa» and «semana santa» are the same name within a hotel.
        Index("seasons_name_lower_uq", "hotel_id", text("lower(name)"), unique=True),
        CheckConstraint("end_date >= start_date", name="valid_date_range"),
    )

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(80))
    start_date: Mapped[date]
    end_date: Mapped[date]
    priority: Mapped[int] = mapped_column(SmallInteger, server_default=text("0"))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))


class SeasonRateModel(HotelScopedMixin, Base):
    __tablename__ = "season_rates"
    __table_args__ = (
        tenant_foreign_key("season_id", "seasons", ondelete="CASCADE"),
        tenant_foreign_key("room_type_id", "room_types"),
        CheckConstraint("price_per_night >= 0", name="price_non_negative"),
    )

    season_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    room_type_id: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    price_per_night: Mapped[Money]


class HotelSettingsModel(Base):
    __tablename__ = "hotel_settings"
    __table_args__ = (
        tenant_foreign_key("updated_by", "users"),
        CheckConstraint("deposit_percentage BETWEEN 0 AND 100", name="deposit_percentage_range"),
        CheckConstraint("hold_hours > 0", name="hold_hours_positive"),
        CheckConstraint("reschedule_validity_value > 0", name="reschedule_validity_positive"),
    )

    hotel_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotels.id"), primary_key=True, server_default=HOTEL_ID_DEFAULT
    )
    deposit_percentage: Mapped[Decimal] = mapped_column(Numeric(5, 2), server_default=text("50"))
    hold_hours: Mapped[int] = mapped_column(SmallInteger, server_default=text("24"))
    reschedule_validity_value: Mapped[int] = mapped_column(SmallInteger, server_default=text("3"))
    reschedule_validity_unit: Mapped[ValidityUnit] = mapped_column(
        ValidityUnitType, server_default=text("'month'")
    )
    check_in_time: Mapped[time] = mapped_column(Time, server_default=text("'15:00'"))
    check_out_time: Mapped[time] = mapped_column(Time, server_default=text("'12:00'"))
    timezone: Mapped[str] = mapped_column(String(50), server_default=text("'America/Mexico_City'"))
    updated_by: Mapped[BigId | None]
    updated_at: Mapped[UpdatedAt]


class ExtraChargeTypeModel(HotelScopedMixin, TimestampsMixin, Base):
    __tablename__ = "extra_charge_types"
    __table_args__ = (
        tenant_unique(),
        # «Mascota» and «mascota» are the same name within a hotel.
        Index("extra_charge_types_name_lower_uq", "hotel_id", text("lower(name)"), unique=True),
        UniqueConstraint("hotel_id", "system_code"),
        CheckConstraint("suggested_amount >= 0", name="suggested_amount_non_negative"),
    )

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(80))
    suggested_amount: Mapped[Money]
    system_code: Mapped[str | None] = mapped_column(String(30))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
