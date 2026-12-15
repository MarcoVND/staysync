"""Multi-tenant platform: hotels (tenants) and the StaySync team that administers them."""

from typing import Any

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, String, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.domain.enums import AuthTokenPurpose, HotelStatus, PlatformRole
from backend.infrastructure.database.base import Base
from backend.infrastructure.database.models.enum_types import (
    AuthTokenPurposeType,
    HotelStatusType,
    PlatformRoleType,
)
from backend.infrastructure.database.models.mixins import (
    BigId,
    CreatedAt,
    PrimaryKey,
    Timestamp,
    TimestampsMixin,
)


class HotelModel(TimestampsMixin, Base):
    __tablename__ = "hotels"
    __table_args__ = (CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name="slug_format"),)

    id: Mapped[PrimaryKey]
    name: Mapped[str] = mapped_column(String(120))
    slug: Mapped[str] = mapped_column(String(60), unique=True)
    contact_email: Mapped[str | None] = mapped_column(String(160))
    contact_phone: Mapped[str | None] = mapped_column(String(30))
    status: Mapped[HotelStatus] = mapped_column(HotelStatusType, server_default=text("'active'"))


class PlatformUserModel(TimestampsMixin, Base):
    __tablename__ = "platform_users"
    __table_args__ = (
        CheckConstraint("NOT mfa_enabled OR totp_secret IS NOT NULL", name="mfa_requires_secret"),
        Index("platform_users_email_lower_uq", text("lower(email)"), unique=True),
    )

    id: Mapped[PrimaryKey]
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[PlatformRole] = mapped_column(PlatformRoleType)
    mfa_enabled: Mapped[bool] = mapped_column(Boolean, server_default=text("false"))
    totp_secret: Mapped[str | None] = mapped_column(String(255))
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    last_login_at: Mapped[Timestamp | None]


class PlatformSessionModel(Base):
    __tablename__ = "platform_sessions"

    id: Mapped[PrimaryKey]
    platform_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("platform_users.id", ondelete="CASCADE"), index=True
    )
    refresh_token_hash: Mapped[str] = mapped_column(String(255), unique=True)
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip_address: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[CreatedAt]
    last_activity_at: Mapped[CreatedAt]
    expires_at: Mapped[Timestamp]
    revoked_at: Mapped[Timestamp | None]


class PlatformAuthTokenModel(Base):
    __tablename__ = "platform_auth_tokens"

    id: Mapped[PrimaryKey]
    platform_user_id: Mapped[int] = mapped_column(
        BigInteger, ForeignKey("platform_users.id", ondelete="CASCADE"), index=True
    )
    purpose: Mapped[AuthTokenPurpose] = mapped_column(AuthTokenPurposeType)
    token_hash: Mapped[str] = mapped_column(String(255), unique=True)
    expires_at: Mapped[Timestamp]
    used_at: Mapped[Timestamp | None]
    created_at: Mapped[CreatedAt]


class PlatformAuditLogModel(Base):
    __tablename__ = "platform_audit_logs"

    id: Mapped[PrimaryKey]
    platform_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("platform_users.id")
    )
    hotel_id: Mapped[int | None] = mapped_column(BigInteger, ForeignKey("hotels.id"))
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[BigId | None]
    old_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    new_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[CreatedAt]
