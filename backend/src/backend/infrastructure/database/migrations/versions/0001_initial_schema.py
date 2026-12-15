"""Initial schema v2 (multi-tenant): 30 tables, 18 enums, 2 views, 6 functions, RLS and roles.

Everything described in docs/bdarchitecture.md. The tables come from the SQLAlchemy models
(Alembic autogenerate); everything the models cannot express is written here by hand: extension,
helper functions, roles, expression indexes, row-level security, SECURITY DEFINER functions, views
and grants.

Runs with the OWNER role. The roles `staysync_app` and `staysync_platform` are created WITHOUT a
password (NOLOGIN); `staysync-migrate` gives them LOGIN and a password from the settings.

Revision ID: 0001
Revises:
Create Date: 2026-12-14
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "staysync_app"
PLATFORM_ROLE = "staysync_platform"

# --- Enum types (shared by several tables, so they are created explicitly and once) ---

platform_role = postgresql.ENUM('super_admin', 'support', name='platform_role', create_type=False)
hotel_status = postgresql.ENUM('trial', 'active', 'suspended', 'cancelled', name='hotel_status', create_type=False)
user_role = postgresql.ENUM('manager', 'receptionist', 'housekeeping', name='user_role', create_type=False)
auth_token_purpose = postgresql.ENUM('password_reset', 'account_setup', name='auth_token_purpose', create_type=False)
room_category = postgresql.ENUM('room', 'apartment', name='room_category', create_type=False)
room_status = postgresql.ENUM('available', 'occupied', 'dirty', 'cleaning', 'out_of_service', name='room_status', create_type=False)
validity_unit = postgresql.ENUM('day', 'month', name='validity_unit', create_type=False)
reservation_status = postgresql.ENUM('pending_deposit', 'confirmed', 'in_house', 'completed', 'cancelled', 'no_show', name='reservation_status', create_type=False)
cancellation_type = postgresql.ENUM('hold_expired', 'guest_request', name='cancellation_type', create_type=False)
reservation_source = postgresql.ENUM('phone', 'message', 'walk_in', name='reservation_source', create_type=False)
id_document_type = postgresql.ENUM('ine', 'passport', 'driver_license', 'other', name='id_document_type', create_type=False)
payment_concept = postgresql.ENUM('deposit', 'balance', 'settlement', name='payment_concept', create_type=False)
payment_method = postgresql.ENUM('cash', 'transfer', 'card_terminal', name='payment_method', create_type=False)
cleaning_task_status = postgresql.ENUM('pending', 'assigned', 'in_progress', 'done', 'cancelled', name='cleaning_task_status', create_type=False)
maintenance_status = postgresql.ENUM('open', 'in_progress', 'closed', name='maintenance_status', create_type=False)
email_type = postgresql.ENUM('reservation_confirmed', 'arrival_reminder', 'reservation_changed', 'reservation_rescheduled', 'reservation_cancelled', 'payment_receipt', 'password_reset', 'account_setup', 'password_changed', name='email_type', create_type=False)
email_status = postgresql.ENUM('queued', 'sent', 'failed', name='email_status', create_type=False)
staff_notification_type = postgresql.ENUM('room_dirty', 'task_assigned', 'maintenance_reported', name='staff_notification_type', create_type=False)

ENUM_TYPES = (
    platform_role, hotel_status, user_role, auth_token_purpose, room_category, room_status,
    validity_unit, reservation_status, cancellation_type, reservation_source, id_document_type,
    payment_concept, payment_method, cleaning_task_status, maintenance_status, email_type,
    email_status, staff_notification_type,
)  # fmt: skip

# Tables with a `hotel_id` column: they get the `tenant_isolation` policy.
HOTEL_SCOPED_TABLES = (
    "users", "user_sessions", "auth_tokens", "push_subscriptions", "audit_logs",
    "locations", "room_types", "rooms", "seasons", "season_rates", "hotel_settings",
    "extra_charge_types", "guests", "reservations", "reservation_rooms",
    "reservation_room_nights", "reservation_status_history", "reservation_charges",
    "cash_shifts", "payments", "payment_lines", "cleaning_tasks", "maintenance_reports",
    "email_notifications", "staff_notifications",
)  # fmt: skip
PLATFORM_TABLES = (
    "platform_users", "platform_sessions", "platform_auth_tokens", "platform_audit_logs",
)  # fmt: skip
VIEWS = ("v_reservation_account", "v_cash_shift_summary")

# Tables with an identity column (all except season_rates and hotel_settings).
HOTEL_SCOPED_TABLES_WITH_IDENTITY = tuple(
    table for table in HOTEL_SCOPED_TABLES if table not in {"season_rates", "hotel_settings"}
)

# What `staysync_app` may delete: everything else is deactivated or kept as history.
APP_DELETABLE_TABLES = ("push_subscriptions", "season_rates", "reservation_room_nights")
# The audit log is append only for the hotels API.
APP_APPEND_ONLY_TABLES = ("audit_logs",)

# --- Raw SQL ---

CURRENT_HOTEL_FUNCTION = """
CREATE FUNCTION app_current_hotel_id() RETURNS bigint
LANGUAGE sql STABLE
AS $$ SELECT nullif(current_setting('app.hotel_id', true), '')::bigint $$
"""

CREATE_ROLE_TEMPLATE = """
DO $$
BEGIN
    IF NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname = '{role}') THEN
        CREATE ROLE {role} NOLOGIN NOSUPERUSER NOBYPASSRLS NOCREATEDB NOCREATEROLE NOREPLICATION;
    END IF;
END
$$
"""

AUTH_FIND_USER_BY_EMAIL = """
CREATE FUNCTION auth_find_user_by_email(p_email text)
RETURNS TABLE (user_id bigint, hotel_id bigint, hotel_status hotel_status)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT u.id, u.hotel_id, h.status
    FROM users u
    JOIN hotels h ON h.id = u.hotel_id
    WHERE lower(u.email) = lower(p_email)
$$
"""

AUTH_FIND_SESSION = """
CREATE FUNCTION auth_find_session(p_refresh_token_hash text)
RETURNS TABLE (session_id bigint, user_id bigint, hotel_id bigint)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT s.id, s.user_id, s.hotel_id
    FROM user_sessions s
    WHERE s.refresh_token_hash = p_refresh_token_hash
$$
"""

AUTH_FIND_TOKEN = """
CREATE FUNCTION auth_find_token(p_token_hash text)
RETURNS TABLE (token_id bigint, user_id bigint, hotel_id bigint, purpose auth_token_purpose)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT t.id, t.user_id, t.hotel_id, t.purpose
    FROM auth_tokens t
    WHERE t.token_hash = p_token_hash
$$
"""

JOBS_ACTIVE_HOTELS = """
CREATE FUNCTION jobs_active_hotels()
RETURNS TABLE (hotel_id bigint, timezone varchar)
LANGUAGE sql STABLE SECURITY DEFINER SET search_path = public, pg_temp
AS $$
    SELECT h.id, s.timezone
    FROM hotels h
    JOIN hotel_settings s ON s.hotel_id = h.id
    WHERE h.status IN ('trial', 'active')
$$
"""

PROVISION_HOTEL = """
CREATE FUNCTION provision_hotel(p_name text, p_slug text, p_timezone text)
RETURNS bigint
LANGUAGE plpgsql SECURITY DEFINER SET search_path = public, pg_temp
AS $$
DECLARE
    v_hotel_id bigint;
BEGIN
    INSERT INTO hotels (name, slug, status) VALUES (p_name, p_slug, 'active')
    RETURNING id INTO v_hotel_id;

    INSERT INTO hotel_settings (hotel_id, timezone) VALUES (v_hotel_id, p_timezone);

    INSERT INTO extra_charge_types (hotel_id, name, suggested_amount, system_code) VALUES
        (v_hotel_id, 'Persona adicional', 0, 'additional_person'),
        (v_hotel_id, 'Salida tardía', 0, 'late_checkout'),
        (v_hotel_id, 'Mascota', 0, 'pet'),
        (v_hotel_id, 'Daños', 0, 'damages');

    RETURN v_hotel_id;
END
$$
"""

# (signature, roles allowed to execute it). EXECUTE is revoked from PUBLIC for all of them.
SECURITY_DEFINER_FUNCTIONS = (
    ("auth_find_user_by_email(text)", (APP_ROLE, PLATFORM_ROLE)),  # platform: duplicate check when inviting a manager
    ("auth_find_session(text)", (APP_ROLE,)),
    ("auth_find_token(text)", (APP_ROLE,)),
    ("jobs_active_hotels()", (APP_ROLE,)),
    ("provision_hotel(text, text, text)", (PLATFORM_ROLE,)),
)

RESERVATION_ACCOUNT_VIEW = """
CREATE VIEW v_reservation_account WITH (security_invoker = true) AS
SELECT
    r.id AS reservation_id,
    r.hotel_id,
    r.folio,
    r.status,
    stay.check_in_date,
    stay.check_out_date,
    lodging.lodging_total,
    round(lodging.lodging_total * r.deposit_percentage / 100, 2) AS deposit_required,
    charges.charges_total,
    paid.deposit_paid,
    paid.paid_total,
    lodging.lodging_total + charges.charges_total - paid.paid_total AS balance_due
FROM reservations r
CROSS JOIN LATERAL (
    SELECT min(rr.check_in_date) AS check_in_date, max(rr.check_out_date) AS check_out_date
    FROM reservation_rooms rr
    WHERE rr.reservation_id = r.id
) stay
CROSS JOIN LATERAL (
    SELECT COALESCE(sum(n.room_rate + n.extra_persons * n.extra_person_rate), 0)::numeric(12, 2)
           AS lodging_total
    FROM reservation_rooms rr
    JOIN reservation_room_nights n ON n.reservation_room_id = rr.id
    WHERE rr.reservation_id = r.id AND rr.released_at IS NULL
) lodging
CROSS JOIN LATERAL (
    SELECT COALESCE(sum(c.quantity * c.unit_amount), 0)::numeric(12, 2) AS charges_total
    FROM reservation_charges c
    WHERE c.reservation_id = r.id
) charges
CROSS JOIN LATERAL (
    SELECT COALESCE(sum(pl.amount) FILTER (WHERE p.concept = 'deposit'), 0)::numeric(12, 2)
               AS deposit_paid,
           COALESCE(sum(pl.amount), 0)::numeric(12, 2) AS paid_total
    FROM payments p
    JOIN payment_lines pl ON pl.payment_id = p.id
    WHERE p.reservation_id = r.id
) paid
"""

CASH_SHIFT_SUMMARY_VIEW = """
CREATE VIEW v_cash_shift_summary WITH (security_invoker = true) AS
SELECT
    s.id AS cash_shift_id,
    s.hotel_id,
    s.user_id,
    s.location_id,
    s.opened_at,
    s.closed_at,
    s.opening_float,
    s.counted_cash,
    totals.cash_total,
    totals.transfer_total,
    totals.terminal_total,
    s.opening_float + totals.cash_total AS expected_cash,
    s.counted_cash - (s.opening_float + totals.cash_total) AS cash_difference
FROM cash_shifts s
CROSS JOIN LATERAL (
    SELECT COALESCE(sum(pl.amount) FILTER (WHERE pl.method = 'cash'), 0)::numeric(12, 2)
               AS cash_total,
           COALESCE(sum(pl.amount) FILTER (WHERE pl.method = 'transfer'), 0)::numeric(12, 2)
               AS transfer_total,
           COALESCE(sum(pl.amount) FILTER (WHERE pl.method = 'card_terminal'), 0)::numeric(12, 2)
               AS terminal_total
    FROM payments p
    JOIN payment_lines pl ON pl.payment_id = p.id
    WHERE p.cash_shift_id = s.id
) totals
"""


def _execute_all(statements: Sequence[str]) -> None:
    for statement in statements:
        op.execute(statement)


def _tables(names: Sequence[str]) -> str:
    return ", ".join(names)


def _create_roles() -> None:
    for role in (APP_ROLE, PLATFORM_ROLE):
        op.execute(CREATE_ROLE_TEMPLATE.format(role=role))


def _create_tables() -> None:
    op.create_table('hotels',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('name', sa.String(length=120), nullable=False),
    sa.Column('slug', sa.String(length=60), nullable=False),
    sa.Column('contact_email', sa.String(length=160), nullable=True),
    sa.Column('contact_phone', sa.String(length=30), nullable=True),
    sa.Column('status', hotel_status, server_default=sa.text("'active'"), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("slug ~ '^[a-z0-9]+(-[a-z0-9]+)*$'", name=op.f('hotels_slug_format')),
    sa.PrimaryKeyConstraint('id', name=op.f('hotels_pkey')),
    sa.UniqueConstraint('slug', name=op.f('hotels_slug_key'))
    )
    op.create_table('platform_users',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=False),
    sa.Column('email', sa.String(length=160), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=True),
    sa.Column('role', platform_role, nullable=False),
    sa.Column('mfa_enabled', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('totp_secret', sa.String(length=255), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('NOT mfa_enabled OR totp_secret IS NOT NULL', name=op.f('platform_users_mfa_requires_secret')),
    sa.PrimaryKeyConstraint('id', name=op.f('platform_users_pkey'))
    )
    op.create_table('extra_charge_types',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('suggested_amount', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('system_code', sa.String(length=30), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('suggested_amount >= 0', name=op.f('extra_charge_types_suggested_amount_non_negative')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('extra_charge_types_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('extra_charge_types_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('extra_charge_types_hotel_id_id_key')),
    sa.UniqueConstraint('hotel_id', 'name', name=op.f('extra_charge_types_hotel_id_name_key')),
    sa.UniqueConstraint('hotel_id', 'system_code', name=op.f('extra_charge_types_hotel_id_system_code_key'))
    )
    op.create_table('guests',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('full_name', sa.String(length=150), nullable=False),
    sa.Column('phone', sa.String(length=30), nullable=False),
    sa.Column('email', sa.String(length=160), nullable=True),
    sa.Column('origin', sa.String(length=120), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('guests_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('guests_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('guests_hotel_id_id_key'))
    )
    op.create_index('ix_guests_full_name', 'guests', ['full_name'], unique=False)
    op.create_index('ix_guests_phone', 'guests', ['phone'], unique=False)
    op.create_table('locations',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('address', sa.String(length=255), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('locations_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('locations_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('locations_hotel_id_id_key')),
    sa.UniqueConstraint('hotel_id', 'name', name=op.f('locations_hotel_id_name_key'))
    )
    op.create_table('platform_audit_logs',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('platform_user_id', sa.BigInteger(), nullable=True),
    sa.Column('hotel_id', sa.BigInteger(), nullable=True),
    sa.Column('action', sa.String(length=60), nullable=False),
    sa.Column('entity_type', sa.String(length=60), nullable=False),
    sa.Column('entity_id', sa.BigInteger(), nullable=True),
    sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('ip_address', postgresql.INET(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('platform_audit_logs_hotel_id_fkey')),
    sa.ForeignKeyConstraint(['platform_user_id'], ['platform_users.id'], name=op.f('platform_audit_logs_platform_user_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('platform_audit_logs_pkey'))
    )
    op.create_table('platform_auth_tokens',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('platform_user_id', sa.BigInteger(), nullable=False),
    sa.Column('purpose', auth_token_purpose, nullable=False),
    sa.Column('token_hash', sa.String(length=255), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['platform_user_id'], ['platform_users.id'], name=op.f('platform_auth_tokens_platform_user_id_fkey'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('platform_auth_tokens_pkey')),
    sa.UniqueConstraint('token_hash', name=op.f('platform_auth_tokens_token_hash_key'))
    )
    op.create_index(op.f('ix_platform_auth_tokens_platform_user_id'), 'platform_auth_tokens', ['platform_user_id'], unique=False)
    op.create_table('platform_sessions',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('platform_user_id', sa.BigInteger(), nullable=False),
    sa.Column('refresh_token_hash', sa.String(length=255), nullable=False),
    sa.Column('user_agent', sa.String(length=255), nullable=True),
    sa.Column('ip_address', postgresql.INET(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_activity_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.ForeignKeyConstraint(['platform_user_id'], ['platform_users.id'], name=op.f('platform_sessions_platform_user_id_fkey'), ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id', name=op.f('platform_sessions_pkey')),
    sa.UniqueConstraint('refresh_token_hash', name=op.f('platform_sessions_refresh_token_hash_key'))
    )
    op.create_index(op.f('ix_platform_sessions_platform_user_id'), 'platform_sessions', ['platform_user_id'], unique=False)
    op.create_table('room_types',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('category', room_category, server_default=sa.text("'room'"), nullable=False),
    sa.Column('description', sa.Text(), nullable=True),
    sa.Column('included_capacity', sa.SmallInteger(), nullable=False),
    sa.Column('max_capacity', sa.SmallInteger(), nullable=False),
    sa.Column('base_price', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('extra_person_price', sa.Numeric(precision=10, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('base_price >= 0', name=op.f('room_types_base_price_non_negative')),
    sa.CheckConstraint('extra_person_price >= 0', name=op.f('room_types_extra_person_price_non_negative')),
    sa.CheckConstraint('included_capacity >= 1', name=op.f('room_types_included_capacity_min')),
    sa.CheckConstraint('max_capacity >= included_capacity', name=op.f('room_types_max_capacity_min')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('room_types_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('room_types_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('room_types_hotel_id_id_key')),
    sa.UniqueConstraint('hotel_id', 'name', name=op.f('room_types_hotel_id_name_key'))
    )
    op.create_table('seasons',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('name', sa.String(length=80), nullable=False),
    sa.Column('start_date', sa.Date(), nullable=False),
    sa.Column('end_date', sa.Date(), nullable=False),
    sa.Column('priority', sa.SmallInteger(), server_default=sa.text('0'), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('end_date >= start_date', name=op.f('seasons_valid_date_range')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('seasons_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('seasons_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('seasons_hotel_id_id_key'))
    )
    op.create_table('rooms',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('location_id', sa.BigInteger(), nullable=False),
    sa.Column('room_type_id', sa.BigInteger(), nullable=False),
    sa.Column('code', sa.String(length=30), nullable=False),
    sa.Column('status', room_status, server_default=sa.text("'available'"), nullable=False),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id', 'location_id'], ['locations.hotel_id', 'locations.id'], name=op.f('rooms_hotel_id_location_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'room_type_id'], ['room_types.hotel_id', 'room_types.id'], name=op.f('rooms_hotel_id_room_type_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('rooms_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('rooms_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('rooms_hotel_id_id_key')),
    sa.UniqueConstraint('location_id', 'code', name=op.f('rooms_location_id_code_key'))
    )
    op.create_table('season_rates',
    sa.Column('season_id', sa.BigInteger(), nullable=False),
    sa.Column('room_type_id', sa.BigInteger(), nullable=False),
    sa.Column('price_per_night', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.CheckConstraint('price_per_night >= 0', name=op.f('season_rates_price_non_negative')),
    sa.ForeignKeyConstraint(['hotel_id', 'room_type_id'], ['room_types.hotel_id', 'room_types.id'], name=op.f('season_rates_hotel_id_room_type_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'season_id'], ['seasons.hotel_id', 'seasons.id'], name=op.f('season_rates_hotel_id_season_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('season_rates_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('season_id', 'room_type_id', name=op.f('season_rates_pkey'))
    )
    op.create_table('users',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('full_name', sa.String(length=120), nullable=False),
    sa.Column('email', sa.String(length=160), nullable=False),
    sa.Column('password_hash', sa.String(length=255), nullable=True),
    sa.Column('role', user_role, nullable=False),
    sa.Column('location_id', sa.BigInteger(), nullable=True),
    sa.Column('is_active', sa.Boolean(), server_default=sa.text('true'), nullable=False),
    sa.Column('last_login_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("role <> 'housekeeping' OR location_id IS NOT NULL", name=op.f('users_housekeeping_requires_location')),
    sa.ForeignKeyConstraint(['hotel_id', 'location_id'], ['locations.hotel_id', 'locations.id'], name=op.f('users_hotel_id_location_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('users_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('users_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('users_hotel_id_id_key'))
    )
    op.create_table('audit_logs',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('platform_user_id', sa.BigInteger(), nullable=True),
    sa.Column('action', sa.String(length=60), nullable=False),
    sa.Column('entity_type', sa.String(length=60), nullable=False),
    sa.Column('entity_id', sa.BigInteger(), nullable=False),
    sa.Column('old_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('new_values', postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    sa.Column('ip_address', postgresql.INET(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.CheckConstraint('NOT (user_id IS NOT NULL AND platform_user_id IS NOT NULL)', name=op.f('audit_logs_single_actor')),
    sa.ForeignKeyConstraint(['hotel_id', 'user_id'], ['users.hotel_id', 'users.id'], name=op.f('audit_logs_hotel_id_user_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('audit_logs_hotel_id_fkey')),
    sa.ForeignKeyConstraint(['platform_user_id'], ['platform_users.id'], name=op.f('audit_logs_platform_user_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('audit_logs_pkey'))
    )
    op.create_table('auth_tokens',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('purpose', auth_token_purpose, nullable=False),
    sa.Column('token_hash', sa.String(length=255), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('used_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id', 'user_id'], ['users.hotel_id', 'users.id'], name=op.f('auth_tokens_hotel_id_user_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('auth_tokens_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('auth_tokens_pkey')),
    sa.UniqueConstraint('token_hash', name=op.f('auth_tokens_token_hash_key'))
    )
    op.create_index('ix_auth_tokens_user_id', 'auth_tokens', ['user_id'], unique=False)
    op.create_table('cash_shifts',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('location_id', sa.BigInteger(), nullable=False),
    sa.Column('opening_float', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('opened_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('counted_cash', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.CheckConstraint('(counted_cash IS NULL) = (closed_at IS NULL)', name=op.f('cash_shifts_close_data_complete')),
    sa.CheckConstraint('counted_cash >= 0', name=op.f('cash_shifts_counted_cash_non_negative')),
    sa.CheckConstraint('opening_float >= 0', name=op.f('cash_shifts_opening_float_non_negative')),
    sa.ForeignKeyConstraint(['hotel_id', 'location_id'], ['locations.hotel_id', 'locations.id'], name=op.f('cash_shifts_hotel_id_location_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'user_id'], ['users.hotel_id', 'users.id'], name=op.f('cash_shifts_hotel_id_user_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('cash_shifts_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('cash_shifts_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('cash_shifts_hotel_id_id_key'))
    )
    op.create_index('cash_shifts_one_open_per_user', 'cash_shifts', ['user_id'], unique=True, postgresql_where=sa.text('closed_at IS NULL'))
    op.create_table('hotel_settings',
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('deposit_percentage', sa.Numeric(precision=5, scale=2), server_default=sa.text('50'), nullable=False),
    sa.Column('hold_hours', sa.SmallInteger(), server_default=sa.text('24'), nullable=False),
    sa.Column('reschedule_validity_value', sa.SmallInteger(), server_default=sa.text('3'), nullable=False),
    sa.Column('reschedule_validity_unit', validity_unit, server_default=sa.text("'month'"), nullable=False),
    sa.Column('check_in_time', sa.Time(), server_default=sa.text("'15:00'"), nullable=False),
    sa.Column('check_out_time', sa.Time(), server_default=sa.text("'12:00'"), nullable=False),
    sa.Column('timezone', sa.String(length=50), server_default=sa.text("'America/Mexico_City'"), nullable=False),
    sa.Column('updated_by', sa.BigInteger(), nullable=True),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint('deposit_percentage BETWEEN 0 AND 100', name=op.f('hotel_settings_deposit_percentage_range')),
    sa.CheckConstraint('hold_hours >= 0', name=op.f('hotel_settings_hold_hours_non_negative')),
    sa.CheckConstraint('reschedule_validity_value > 0', name=op.f('hotel_settings_reschedule_validity_positive')),
    sa.ForeignKeyConstraint(['hotel_id', 'updated_by'], ['users.hotel_id', 'users.id'], name=op.f('hotel_settings_hotel_id_updated_by_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('hotel_settings_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('hotel_id', name=op.f('hotel_settings_pkey'))
    )
    op.create_table('maintenance_reports',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('room_id', sa.BigInteger(), nullable=False),
    sa.Column('reported_by', sa.BigInteger(), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('photo_path', sa.String(length=255), nullable=True),
    sa.Column('blocks_room', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('status', maintenance_status, server_default=sa.text("'open'"), nullable=False),
    sa.Column('resolution_notes', sa.Text(), nullable=True),
    sa.Column('closed_by', sa.BigInteger(), nullable=True),
    sa.Column('closed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.CheckConstraint("(status = 'closed') = (closed_at IS NOT NULL)", name=op.f('maintenance_reports_closed_at_matches_status')),
    sa.ForeignKeyConstraint(['hotel_id', 'closed_by'], ['users.hotel_id', 'users.id'], name=op.f('maintenance_reports_hotel_id_closed_by_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'reported_by'], ['users.hotel_id', 'users.id'], name=op.f('maintenance_reports_hotel_id_reported_by_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'room_id'], ['rooms.hotel_id', 'rooms.id'], name=op.f('maintenance_reports_hotel_id_room_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('maintenance_reports_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('maintenance_reports_pkey'))
    )
    op.create_index('ix_maintenance_reports_room_id', 'maintenance_reports', ['room_id'], unique=False)
    op.create_table('push_subscriptions',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('endpoint', sa.Text(), nullable=False),
    sa.Column('p256dh_key', sa.String(length=255), nullable=False),
    sa.Column('auth_key', sa.String(length=255), nullable=False),
    sa.Column('user_agent', sa.String(length=255), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id', 'user_id'], ['users.hotel_id', 'users.id'], name=op.f('push_subscriptions_hotel_id_user_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('push_subscriptions_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('push_subscriptions_pkey')),
    sa.UniqueConstraint('endpoint', name=op.f('push_subscriptions_endpoint_key'))
    )
    op.create_index('ix_push_subscriptions_user_id', 'push_subscriptions', ['user_id'], unique=False)
    op.create_table('reservations',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('folio', sa.String(length=20), nullable=False),
    sa.Column('guest_id', sa.BigInteger(), nullable=False),
    sa.Column('status', reservation_status, server_default=sa.text("'pending_deposit'"), nullable=False),
    sa.Column('source', reservation_source, nullable=True),
    sa.Column('deposit_percentage', sa.Numeric(precision=5, scale=2), nullable=False),
    sa.Column('hold_expires_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('confirmed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('actual_check_in_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('id_document_type', id_document_type, nullable=True),
    sa.Column('id_document_number', sa.String(length=40), nullable=True),
    sa.Column('actual_check_out_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('cancellation_type', cancellation_type, nullable=True),
    sa.Column('cancelled_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.CheckConstraint("(status = 'cancelled') = (cancellation_type IS NOT NULL)", name=op.f('reservations_cancellation_type_matches_status')),
    sa.CheckConstraint('(id_document_type IS NULL) = (id_document_number IS NULL)', name=op.f('reservations_id_document_complete')),
    sa.CheckConstraint('actual_check_out_at >= actual_check_in_at', name=op.f('reservations_check_out_after_check_in')),
    sa.CheckConstraint('deposit_percentage BETWEEN 0 AND 100', name=op.f('reservations_deposit_percentage_range')),
    sa.ForeignKeyConstraint(['hotel_id', 'created_by'], ['users.hotel_id', 'users.id'], name=op.f('reservations_hotel_id_created_by_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'guest_id'], ['guests.hotel_id', 'guests.id'], name=op.f('reservations_hotel_id_guest_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('reservations_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('reservations_pkey')),
    sa.UniqueConstraint('hotel_id', 'folio', name=op.f('reservations_hotel_id_folio_key')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('reservations_hotel_id_id_key'))
    )
    op.create_table('user_sessions',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('refresh_token_hash', sa.String(length=255), nullable=False),
    sa.Column('user_agent', sa.String(length=255), nullable=True),
    sa.Column('ip_address', postgresql.INET(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('last_activity_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('expires_at', sa.DateTime(timezone=True), nullable=False),
    sa.Column('revoked_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id', 'user_id'], ['users.hotel_id', 'users.id'], name=op.f('user_sessions_hotel_id_user_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('user_sessions_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('user_sessions_pkey')),
    sa.UniqueConstraint('refresh_token_hash', name=op.f('user_sessions_refresh_token_hash_key'))
    )
    op.create_index('ix_user_sessions_user_id', 'user_sessions', ['user_id'], unique=False)
    op.create_table('payments',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('reservation_id', sa.BigInteger(), nullable=False),
    sa.Column('cash_shift_id', sa.BigInteger(), nullable=False),
    sa.Column('concept', payment_concept, nullable=False),
    sa.Column('receipt_number', sa.String(length=20), nullable=False),
    sa.Column('printed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('notes', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id', 'cash_shift_id'], ['cash_shifts.hotel_id', 'cash_shifts.id'], name=op.f('payments_hotel_id_cash_shift_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'reservation_id'], ['reservations.hotel_id', 'reservations.id'], name=op.f('payments_hotel_id_reservation_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('payments_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('payments_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('payments_hotel_id_id_key')),
    sa.UniqueConstraint('hotel_id', 'receipt_number', name=op.f('payments_hotel_id_receipt_number_key'))
    )
    op.create_index('ix_payments_cash_shift_id', 'payments', ['cash_shift_id'], unique=False)
    op.create_index('ix_payments_reservation_id', 'payments', ['reservation_id'], unique=False)
    op.create_table('reservation_rooms',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('reservation_id', sa.BigInteger(), nullable=False),
    sa.Column('room_id', sa.BigInteger(), nullable=False),
    sa.Column('check_in_date', sa.Date(), nullable=False),
    sa.Column('check_out_date', sa.Date(), nullable=False),
    sa.Column('guests_count', sa.SmallInteger(), nullable=False),
    sa.Column('released_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    postgresql.ExcludeConstraint((sa.column('room_id'), '='), (sa.text("daterange(check_in_date, check_out_date, '[)')"), '&&'), where=sa.text('released_at IS NULL'), using='gist', name='reservation_rooms_no_overlap'),
    sa.CheckConstraint('check_out_date > check_in_date', name=op.f('reservation_rooms_check_out_after_check_in')),
    sa.CheckConstraint('guests_count >= 1', name=op.f('reservation_rooms_guests_count_min')),
    sa.ForeignKeyConstraint(['hotel_id', 'reservation_id'], ['reservations.hotel_id', 'reservations.id'], name=op.f('reservation_rooms_hotel_id_reservation_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hotel_id', 'room_id'], ['rooms.hotel_id', 'rooms.id'], name=op.f('reservation_rooms_hotel_id_room_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('reservation_rooms_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('reservation_rooms_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('reservation_rooms_hotel_id_id_key'))
    )
    op.create_index('ix_reservation_rooms_reservation_id', 'reservation_rooms', ['reservation_id'], unique=False)
    op.create_table('reservation_status_history',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('reservation_id', sa.BigInteger(), nullable=False),
    sa.Column('from_status', reservation_status, nullable=True),
    sa.Column('to_status', reservation_status, nullable=False),
    sa.Column('is_rollback', sa.Boolean(), server_default=sa.text('false'), nullable=False),
    sa.Column('reason', sa.String(length=255), nullable=True),
    sa.Column('changed_by', sa.BigInteger(), nullable=True),
    sa.Column('changed_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id', 'changed_by'], ['users.hotel_id', 'users.id'], name=op.f('reservation_status_history_hotel_id_changed_by_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'reservation_id'], ['reservations.hotel_id', 'reservations.id'], name=op.f('reservation_status_history_hotel_id_reservation_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('reservation_status_history_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('reservation_status_history_pkey'))
    )
    op.create_index('ix_reservation_status_history_reservation_id', 'reservation_status_history', ['reservation_id'], unique=False)
    op.create_table('cleaning_tasks',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('room_id', sa.BigInteger(), nullable=False),
    sa.Column('reservation_room_id', sa.BigInteger(), nullable=True),
    sa.Column('status', cleaning_task_status, server_default=sa.text("'pending'"), nullable=False),
    sa.Column('assigned_to', sa.BigInteger(), nullable=True),
    sa.Column('assigned_by', sa.BigInteger(), nullable=True),
    sa.Column('assigned_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('finished_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.CheckConstraint("status IN ('pending', 'cancelled') OR assigned_to IS NOT NULL", name=op.f('cleaning_tasks_assignee_required')),
    sa.CheckConstraint('finished_at >= started_at', name=op.f('cleaning_tasks_finish_after_start')),
    sa.ForeignKeyConstraint(['hotel_id', 'assigned_by'], ['users.hotel_id', 'users.id'], name=op.f('cleaning_tasks_hotel_id_assigned_by_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'assigned_to'], ['users.hotel_id', 'users.id'], name=op.f('cleaning_tasks_hotel_id_assigned_to_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'reservation_room_id'], ['reservation_rooms.hotel_id', 'reservation_rooms.id'], name=op.f('cleaning_tasks_hotel_id_reservation_room_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'room_id'], ['rooms.hotel_id', 'rooms.id'], name=op.f('cleaning_tasks_hotel_id_room_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('cleaning_tasks_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('cleaning_tasks_pkey')),
    sa.UniqueConstraint('hotel_id', 'id', name=op.f('cleaning_tasks_hotel_id_id_key'))
    )
    op.create_index('cleaning_tasks_one_open_per_room', 'cleaning_tasks', ['room_id'], unique=True, postgresql_where=sa.text("status IN ('pending', 'assigned', 'in_progress')"))
    op.create_table('email_notifications',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('type', email_type, nullable=False),
    sa.Column('recipient_email', sa.String(length=160), nullable=False),
    sa.Column('reservation_id', sa.BigInteger(), nullable=True),
    sa.Column('payment_id', sa.BigInteger(), nullable=True),
    sa.Column('user_id', sa.BigInteger(), nullable=True),
    sa.Column('status', email_status, server_default=sa.text("'queued'"), nullable=False),
    sa.Column('scheduled_for', sa.DateTime(timezone=True), nullable=True),
    sa.Column('provider_message_id', sa.String(length=100), nullable=True),
    sa.Column('error_message', sa.Text(), nullable=True),
    sa.Column('sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.CheckConstraint("status <> 'sent' OR sent_at IS NOT NULL", name=op.f('email_notifications_sent_requires_sent_at')),
    sa.ForeignKeyConstraint(['hotel_id', 'payment_id'], ['payments.hotel_id', 'payments.id'], name=op.f('email_notifications_hotel_id_payment_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'reservation_id'], ['reservations.hotel_id', 'reservations.id'], name=op.f('email_notifications_hotel_id_reservation_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'user_id'], ['users.hotel_id', 'users.id'], name=op.f('email_notifications_hotel_id_user_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('email_notifications_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('email_notifications_pkey'))
    )
    op.create_index('ix_email_notifications_reservation_id', 'email_notifications', ['reservation_id'], unique=False)
    op.create_table('payment_lines',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('payment_id', sa.BigInteger(), nullable=False),
    sa.Column('method', payment_method, nullable=False),
    sa.Column('amount', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('amount_received', sa.Numeric(precision=10, scale=2), nullable=True),
    sa.Column('reference', sa.String(length=60), nullable=True),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.CheckConstraint("amount_received IS NULL OR (method = 'cash' AND amount_received >= amount)", name=op.f('payment_lines_amount_received_cash_only')),
    sa.CheckConstraint("method = 'cash' OR reference IS NOT NULL", name=op.f('payment_lines_reference')),
    sa.CheckConstraint('amount > 0', name=op.f('payment_lines_amount_positive')),
    sa.ForeignKeyConstraint(['hotel_id', 'payment_id'], ['payments.hotel_id', 'payments.id'], name=op.f('payment_lines_hotel_id_payment_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('payment_lines_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('payment_lines_pkey'))
    )
    op.create_index('ix_payment_lines_payment_id', 'payment_lines', ['payment_id'], unique=False)
    op.create_table('reservation_charges',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('reservation_id', sa.BigInteger(), nullable=False),
    sa.Column('reservation_room_id', sa.BigInteger(), nullable=True),
    sa.Column('extra_charge_type_id', sa.BigInteger(), nullable=True),
    sa.Column('description', sa.String(length=255), nullable=True),
    sa.Column('quantity', sa.SmallInteger(), server_default=sa.text('1'), nullable=False),
    sa.Column('unit_amount', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('created_by', sa.BigInteger(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.CheckConstraint('extra_charge_type_id IS NOT NULL OR description IS NOT NULL', name=op.f('reservation_charges_free_charge_requires_description')),
    sa.CheckConstraint('quantity > 0', name=op.f('reservation_charges_quantity_positive')),
    sa.CheckConstraint('unit_amount >= 0', name=op.f('reservation_charges_unit_amount_non_negative')),
    sa.ForeignKeyConstraint(['hotel_id', 'created_by'], ['users.hotel_id', 'users.id'], name=op.f('reservation_charges_hotel_id_created_by_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'extra_charge_type_id'], ['extra_charge_types.hotel_id', 'extra_charge_types.id'], name=op.f('reservation_charges_hotel_id_extra_charge_type_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'reservation_id'], ['reservations.hotel_id', 'reservations.id'], name=op.f('reservation_charges_hotel_id_reservation_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hotel_id', 'reservation_room_id'], ['reservation_rooms.hotel_id', 'reservation_rooms.id'], name=op.f('reservation_charges_hotel_id_reservation_room_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('reservation_charges_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('reservation_charges_pkey'))
    )
    op.create_index('ix_reservation_charges_reservation_id', 'reservation_charges', ['reservation_id'], unique=False)
    op.create_table('reservation_room_nights',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('reservation_room_id', sa.BigInteger(), nullable=False),
    sa.Column('night_date', sa.Date(), nullable=False),
    sa.Column('season_id', sa.BigInteger(), nullable=True),
    sa.Column('room_rate', sa.Numeric(precision=10, scale=2), nullable=False),
    sa.Column('extra_persons', sa.SmallInteger(), server_default=sa.text('0'), nullable=False),
    sa.Column('extra_person_rate', sa.Numeric(precision=10, scale=2), server_default=sa.text('0'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.CheckConstraint('extra_person_rate >= 0', name=op.f('reservation_room_nights_extra_person_rate_non_negative')),
    sa.CheckConstraint('extra_persons >= 0', name=op.f('reservation_room_nights_extra_persons_non_negative')),
    sa.CheckConstraint('room_rate >= 0', name=op.f('reservation_room_nights_room_rate_non_negative')),
    sa.ForeignKeyConstraint(['hotel_id', 'reservation_room_id'], ['reservation_rooms.hotel_id', 'reservation_rooms.id'], name=op.f('reservation_room_nights_hotel_id_reservation_room_id_fkey'), ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['hotel_id', 'season_id'], ['seasons.hotel_id', 'seasons.id'], name=op.f('reservation_room_nights_hotel_id_season_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('reservation_room_nights_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('reservation_room_nights_pkey')),
    sa.UniqueConstraint('reservation_room_id', 'night_date', name=op.f('reservation_room_nights_reservation_room_id_night_date_key'))
    )
    op.create_table('staff_notifications',
    sa.Column('id', sa.BigInteger(), sa.Identity(always=False), nullable=False),
    sa.Column('user_id', sa.BigInteger(), nullable=False),
    sa.Column('type', staff_notification_type, nullable=False),
    sa.Column('title', sa.String(length=120), nullable=False),
    sa.Column('body', sa.String(length=255), nullable=True),
    sa.Column('room_id', sa.BigInteger(), nullable=True),
    sa.Column('cleaning_task_id', sa.BigInteger(), nullable=True),
    sa.Column('push_sent_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('read_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
    sa.Column('hotel_id', sa.BigInteger(), server_default=sa.text('app_current_hotel_id()'), nullable=False),
    sa.ForeignKeyConstraint(['hotel_id', 'cleaning_task_id'], ['cleaning_tasks.hotel_id', 'cleaning_tasks.id'], name=op.f('staff_notifications_hotel_id_cleaning_task_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'room_id'], ['rooms.hotel_id', 'rooms.id'], name=op.f('staff_notifications_hotel_id_room_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id', 'user_id'], ['users.hotel_id', 'users.id'], name=op.f('staff_notifications_hotel_id_user_id_fkey')),
    sa.ForeignKeyConstraint(['hotel_id'], ['hotels.id'], name=op.f('staff_notifications_hotel_id_fkey')),
    sa.PrimaryKeyConstraint('id', name=op.f('staff_notifications_pkey'))
    )
    op.create_index('ix_staff_notifications_user_id', 'staff_notifications', ['user_id'], unique=False)


def _drop_tables() -> None:
    op.drop_table('staff_notifications')
    op.drop_table('reservation_room_nights')
    op.drop_table('reservation_charges')
    op.drop_table('payment_lines')
    op.drop_table('email_notifications')
    op.drop_table('cleaning_tasks')
    op.drop_table('reservation_status_history')
    op.drop_table('reservation_rooms')
    op.drop_table('payments')
    op.drop_table('user_sessions')
    op.drop_table('reservations')
    op.drop_table('push_subscriptions')
    op.drop_table('maintenance_reports')
    op.drop_table('hotel_settings')
    op.drop_table('cash_shifts')
    op.drop_table('auth_tokens')
    op.drop_table('audit_logs')
    op.drop_table('users')
    op.drop_table('season_rates')
    op.drop_table('rooms')
    op.drop_table('seasons')
    op.drop_table('room_types')
    op.drop_table('platform_sessions')
    op.drop_table('platform_auth_tokens')
    op.drop_table('platform_audit_logs')
    op.drop_table('locations')
    op.drop_table('guests')
    op.drop_table('extra_charge_types')
    op.drop_table('platform_users')
    op.drop_table('hotels')


def _create_expression_indexes() -> None:
    # One email = one user in the whole platform (the login does not ask for a hotel).
    op.execute("CREATE UNIQUE INDEX users_email_lower_uq ON users (lower(email))")
    op.execute("CREATE UNIQUE INDEX platform_users_email_lower_uq ON platform_users (lower(email))")


def _enable_row_level_security() -> None:
    for table in HOTEL_SCOPED_TABLES:
        op.execute(f"ALTER TABLE {table} ENABLE ROW LEVEL SECURITY")
        op.execute(
            f"CREATE POLICY tenant_isolation ON {table} "
            "USING (hotel_id = app_current_hotel_id()) "
            "WITH CHECK (hotel_id = app_current_hotel_id())"
        )
    # hotels: the hotels API only sees its own hotel; the admin panel sees and updates all of them.
    op.execute("ALTER TABLE hotels ENABLE ROW LEVEL SECURITY")
    _execute_all(
        [
            f"CREATE POLICY hotels_app_select ON hotels FOR SELECT TO {APP_ROLE} "
            "USING (id = app_current_hotel_id())",
            f"CREATE POLICY hotels_platform_select ON hotels FOR SELECT TO {PLATFORM_ROLE} USING (true)",
            f"CREATE POLICY hotels_platform_update ON hotels FOR UPDATE TO {PLATFORM_ROLE} "
            "USING (true) WITH CHECK (true)",
        ]
    )
    # platform_* tables have no RLS: the separation is done with privileges.


def _create_functions_and_views() -> None:
    _execute_all(
        [
            AUTH_FIND_USER_BY_EMAIL,
            AUTH_FIND_SESSION,
            AUTH_FIND_TOKEN,
            JOBS_ACTIVE_HOTELS,
            PROVISION_HOTEL,
            RESERVATION_ACCOUNT_VIEW,
            CASH_SHIFT_SUMMARY_VIEW,
        ]
    )


def _grant_privileges() -> None:
    """Neither role owns anything. Everything not granted here is denied."""
    for function, roles in SECURITY_DEFINER_FUNCTIONS:
        op.execute(f"REVOKE EXECUTE ON FUNCTION {function} FROM PUBLIC")
        for role in roles:
            op.execute(f"GRANT EXECUTE ON FUNCTION {function} TO {role}")

    op.execute(f"GRANT USAGE ON SCHEMA public TO {APP_ROLE}, {PLATFORM_ROLE}")

    # staysync_app: the hotels API.
    app_read_write = [t for t in HOTEL_SCOPED_TABLES if t not in APP_APPEND_ONLY_TABLES]
    _execute_all(
        [
            f"GRANT SELECT, INSERT, UPDATE ON {_tables(app_read_write)} TO {APP_ROLE}",
            f"GRANT SELECT, INSERT ON {_tables(APP_APPEND_ONLY_TABLES)} TO {APP_ROLE}",
            f"GRANT DELETE ON {_tables(APP_DELETABLE_TABLES)} TO {APP_ROLE}",
            f"GRANT SELECT ON hotels TO {APP_ROLE}",
            f"REVOKE ALL ON {_tables(PLATFORM_TABLES)} FROM {APP_ROLE}",
            f"GRANT SELECT ON {_tables(VIEWS)} TO {APP_ROLE}",
        ]
    )
    for table in HOTEL_SCOPED_TABLES_WITH_IDENTITY:
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE {table}_id_seq TO {APP_ROLE}")

    # staysync_platform: the admin panel. Reads everything, writes only what it needs.
    _execute_all(
        [
            f"GRANT SELECT ON hotels, {_tables(HOTEL_SCOPED_TABLES)}, {_tables(PLATFORM_TABLES)}, "
            f"{_tables(VIEWS)} TO {PLATFORM_ROLE}",
            f"GRANT UPDATE ON hotels TO {PLATFORM_ROLE}",
            f"GRANT INSERT, UPDATE ON platform_users, platform_sessions, platform_auth_tokens "
            f"TO {PLATFORM_ROLE}",
            f"GRANT INSERT ON platform_audit_logs TO {PLATFORM_ROLE}",
            # Inviting the first manager of a hotel, and the audit trail of support access.
            f"GRANT INSERT ON users, auth_tokens, email_notifications, audit_logs TO {PLATFORM_ROLE}",
            f"GRANT UPDATE (used_at) ON auth_tokens TO {PLATFORM_ROLE}",
            f"GRANT USAGE, SELECT ON ALL SEQUENCES IN SCHEMA public TO {PLATFORM_ROLE}",
        ]
    )


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS btree_gist")
    # Needed before the tables: it is the default of every `hotel_id` column.
    op.execute(CURRENT_HOTEL_FUNCTION)
    _create_roles()
    for enum_type in ENUM_TYPES:
        enum_type.create(op.get_bind(), checkfirst=False)
    _create_tables()
    _create_expression_indexes()
    _enable_row_level_security()
    _create_functions_and_views()
    _grant_privileges()


def downgrade() -> None:
    """Drops only the objects of this database. The cluster-wide roles are kept: other databases may use them."""
    for view in VIEWS:
        op.execute(f"DROP VIEW IF EXISTS {view}")
    for function, _roles in SECURITY_DEFINER_FUNCTIONS:
        op.execute(f"DROP FUNCTION IF EXISTS {function}")
    _drop_tables()
    op.execute("DROP FUNCTION IF EXISTS app_current_hotel_id()")
    for enum_type in reversed(ENUM_TYPES):
        enum_type.drop(op.get_bind(), checkfirst=False)
    op.execute("DROP EXTENSION IF EXISTS btree_gist")
    op.execute(f"REVOKE USAGE ON SCHEMA public FROM {APP_ROLE}, {PLATFORM_ROLE}")
