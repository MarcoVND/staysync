"""Building blocks shared by every model."""

from datetime import datetime
from decimal import Decimal
from typing import Annotated

from sqlalchemy import (
    BigInteger,
    DateTime,
    ForeignKey,
    ForeignKeyConstraint,
    Identity,
    Numeric,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ENUM
from sqlalchemy.orm import Mapped, mapped_column

PrimaryKey = Annotated[int, mapped_column(BigInteger, Identity(), primary_key=True)]
BigId = Annotated[int, mapped_column(BigInteger)]
Timestamp = Annotated[datetime, mapped_column(DateTime(timezone=True))]
CreatedAt = Annotated[
    datetime, mapped_column(DateTime(timezone=True), server_default=func.now())
]
UpdatedAt = Annotated[
    datetime,
    mapped_column(DateTime(timezone=True), server_default=func.now(), onupdate=func.now()),
]
Money = Annotated[Decimal, mapped_column(Numeric(10, 2))]

HOTEL_ID_DEFAULT = text("app_current_hotel_id()")


def postgres_enum(enum_class: type, name: str) -> ENUM:
    """PostgreSQL enum that stores the lower case member values. The type is created by the migration."""
    return ENUM(
        enum_class,
        name=name,
        values_callable=lambda members: [member.value for member in members],
        create_type=False,
    )


class HotelScopedMixin:
    """Tenant column: filled from the transaction's `app.hotel_id` unless given explicitly."""

    hotel_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("hotels.id"), server_default=HOTEL_ID_DEFAULT
    )


class TimestampsMixin:
    created_at: Mapped[CreatedAt]
    updated_at: Mapped[UpdatedAt]


def tenant_foreign_key(
    column: str, referred_table: str, *, ondelete: str | None = None
) -> ForeignKeyConstraint:
    """Composite FK `(hotel_id, column) -> referred_table (hotel_id, id)`: rows cannot point to another hotel."""
    return ForeignKeyConstraint(
        ["hotel_id", column],
        [f"{referred_table}.hotel_id", f"{referred_table}.id"],
        ondelete=ondelete,
    )


def tenant_unique() -> UniqueConstraint:
    """`UNIQUE (hotel_id, id)`: the target of the composite FKs of the child tables."""
    return UniqueConstraint("hotel_id", "id")
