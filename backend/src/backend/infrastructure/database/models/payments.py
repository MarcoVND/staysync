"""Cash shifts, payments and payment lines."""

from decimal import Decimal

from sqlalchemy import CheckConstraint, Index, Numeric, String, Text, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column

from backend.domain.enums import PaymentConcept, PaymentMethod
from backend.infrastructure.database.base import Base
from backend.infrastructure.database.models.enum_types import PaymentConceptType, PaymentMethodType
from backend.infrastructure.database.models.mixins import (
    BigId,
    CreatedAt,
    HotelScopedMixin,
    Money,
    PrimaryKey,
    Timestamp,
    tenant_foreign_key,
    tenant_unique,
)


class CashShiftModel(HotelScopedMixin, Base):
    __tablename__ = "cash_shifts"
    __table_args__ = (
        tenant_unique(),
        tenant_foreign_key("user_id", "users"),
        tenant_foreign_key("location_id", "locations"),
        CheckConstraint("opening_float >= 0", name="opening_float_non_negative"),
        CheckConstraint("counted_cash >= 0", name="counted_cash_non_negative"),
        CheckConstraint(
            "(counted_cash IS NULL) = (closed_at IS NULL)", name="close_data_complete"
        ),
        # At most one open shift per user.
        Index(
            "cash_shifts_one_open_per_user",
            "user_id",
            unique=True,
            postgresql_where=text("closed_at IS NULL"),
        ),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[BigId]
    location_id: Mapped[BigId]
    opening_float: Mapped[Money]
    opened_at: Mapped[CreatedAt]
    counted_cash: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    closed_at: Mapped[Timestamp | None]
    notes: Mapped[str | None] = mapped_column(Text)


class PaymentModel(HotelScopedMixin, Base):
    __tablename__ = "payments"
    __table_args__ = (
        tenant_unique(),
        UniqueConstraint("hotel_id", "receipt_number"),
        tenant_foreign_key("reservation_id", "reservations"),
        tenant_foreign_key("cash_shift_id", "cash_shifts"),
        Index("ix_payments_reservation_id", "reservation_id"),
        Index("ix_payments_cash_shift_id", "cash_shift_id"),
    )

    id: Mapped[PrimaryKey]
    reservation_id: Mapped[BigId]
    cash_shift_id: Mapped[BigId]
    concept: Mapped[PaymentConcept] = mapped_column(PaymentConceptType)
    receipt_number: Mapped[str] = mapped_column(String(20))
    printed_at: Mapped[Timestamp | None]
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[CreatedAt]


class PaymentLineModel(HotelScopedMixin, Base):
    __tablename__ = "payment_lines"
    __table_args__ = (
        tenant_foreign_key("payment_id", "payments", ondelete="CASCADE"),
        CheckConstraint("amount > 0", name="amount_positive"),
        CheckConstraint(
            "amount_received IS NULL OR (method = 'cash' AND amount_received >= amount)",
            name="amount_received_cash_only",
        ),
        CheckConstraint("method = 'cash' OR reference IS NOT NULL", name="reference"),
        Index("ix_payment_lines_payment_id", "payment_id"),
    )

    id: Mapped[PrimaryKey]
    payment_id: Mapped[BigId]
    method: Mapped[PaymentMethod] = mapped_column(PaymentMethodType)
    amount: Mapped[Money]
    amount_received: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    reference: Mapped[str | None] = mapped_column(String(60))
