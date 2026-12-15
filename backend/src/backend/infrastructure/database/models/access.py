"""Access and users of a hotel."""

from typing import Any

from sqlalchemy import BigInteger, Boolean, CheckConstraint, ForeignKey, Index, String, Text, text
from sqlalchemy.dialects.postgresql import INET, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from backend.domain.enums import AuthTokenPurpose
from backend.domain.users import UserRole
from backend.infrastructure.database.base import Base
from backend.infrastructure.database.models.enum_types import AuthTokenPurposeType, UserRoleType
from backend.infrastructure.database.models.mixins import (
    BigId,
    CreatedAt,
    HotelScopedMixin,
    PrimaryKey,
    Timestamp,
    TimestampsMixin,
    tenant_foreign_key,
    tenant_unique,
)


class UserModel(HotelScopedMixin, TimestampsMixin, Base):
    __tablename__ = "users"
    __table_args__ = (
        tenant_unique(),
        tenant_foreign_key("location_id", "locations"),
        CheckConstraint(
            "role <> 'housekeeping' OR location_id IS NOT NULL",
            name="housekeeping_requires_location",
        ),
        # The email identifies one user across ALL hotels, so the login needs no hotel selector.
        Index("users_email_lower_uq", text("lower(email)"), unique=True),
    )

    id: Mapped[PrimaryKey]
    full_name: Mapped[str] = mapped_column(String(120))
    email: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str | None] = mapped_column(String(255))
    role: Mapped[UserRole] = mapped_column(UserRoleType)
    location_id: Mapped[BigId | None]
    is_active: Mapped[bool] = mapped_column(Boolean, server_default=text("true"))
    last_login_at: Mapped[Timestamp | None]


class UserSessionModel(HotelScopedMixin, Base):
    __tablename__ = "user_sessions"
    __table_args__ = (
        tenant_foreign_key("user_id", "users", ondelete="CASCADE"),
        Index("ix_user_sessions_user_id", "user_id"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[BigId]
    # Holds the SHA-256 of the opaque session token. The column keeps the name
    # documented in docs/bdarchitecture.md even though no refresh token exists.
    refresh_token_hash: Mapped[str] = mapped_column(String(255), unique=True)
    user_agent: Mapped[str | None] = mapped_column(String(255))
    ip_address: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[CreatedAt]
    last_activity_at: Mapped[CreatedAt]
    expires_at: Mapped[Timestamp]
    revoked_at: Mapped[Timestamp | None]


class AuthTokenModel(HotelScopedMixin, Base):
    __tablename__ = "auth_tokens"
    __table_args__ = (
        tenant_foreign_key("user_id", "users", ondelete="CASCADE"),
        Index("ix_auth_tokens_user_id", "user_id"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[BigId]
    purpose: Mapped[AuthTokenPurpose] = mapped_column(AuthTokenPurposeType)
    token_hash: Mapped[str] = mapped_column(String(255), unique=True)
    expires_at: Mapped[Timestamp]
    used_at: Mapped[Timestamp | None]
    created_at: Mapped[CreatedAt]


class PushSubscriptionModel(HotelScopedMixin, Base):
    __tablename__ = "push_subscriptions"
    __table_args__ = (
        tenant_foreign_key("user_id", "users", ondelete="CASCADE"),
        Index("ix_push_subscriptions_user_id", "user_id"),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[BigId]
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh_key: Mapped[str] = mapped_column(String(255))
    auth_key: Mapped[str] = mapped_column(String(255))
    user_agent: Mapped[str | None] = mapped_column(String(255))
    created_at: Mapped[CreatedAt]


class AuditLogModel(HotelScopedMixin, Base):
    __tablename__ = "audit_logs"
    __table_args__ = (
        tenant_foreign_key("user_id", "users"),
        CheckConstraint(
            "NOT (user_id IS NOT NULL AND platform_user_id IS NOT NULL)", name="single_actor"
        ),
    )

    id: Mapped[PrimaryKey]
    user_id: Mapped[BigId | None]
    platform_user_id: Mapped[int | None] = mapped_column(
        BigInteger, ForeignKey("platform_users.id")
    )
    action: Mapped[str] = mapped_column(String(60))
    entity_type: Mapped[str] = mapped_column(String(60))
    entity_id: Mapped[BigId]
    old_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    new_values: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    ip_address: Mapped[str | None] = mapped_column(INET)
    created_at: Mapped[CreatedAt]
