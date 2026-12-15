"""Failed login attempts shared by every API process (TEC-04): table `login_attempts`.

The limit of 5 failed attempts per (scope, email, IP) every 15 minutes cannot live in the memory of
one API process (there may be several), so the attempts are stored in PostgreSQL. The table has no
`hotel_id` and no row-level security: at login the hotel of the email is not known yet (the email
may not even exist), and the same table serves the StaySync admin panel (`scope = 'platform'`).

Runs with the OWNER role, like every migration.

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-14
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0002"
down_revision: str | None = "0001"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "staysync_app"
PLATFORM_ROLE = "staysync_platform"

login_scope = postgresql.ENUM("hotel", "platform", name="login_scope", create_type=False)


def upgrade() -> None:
    login_scope.create(op.get_bind(), checkfirst=False)
    op.create_table(
        "login_attempts",
        sa.Column("id", sa.BigInteger(), sa.Identity(), nullable=False),
        sa.Column("scope", login_scope, nullable=False),
        sa.Column("email", sa.String(length=160), nullable=False),
        sa.Column("ip_address", postgresql.INET(), nullable=True),
        sa.Column(
            "attempted_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.PrimaryKeyConstraint("id", name="login_attempts_pkey"),
    )
    op.create_index(
        "ix_login_attempts_key",
        "login_attempts",
        ["scope", sa.text("lower(email)"), "ip_address", "attempted_at"],
    )
    for role in (APP_ROLE, PLATFORM_ROLE):
        op.execute(f"GRANT SELECT, INSERT, DELETE ON login_attempts TO {role}")
        op.execute(f"GRANT USAGE, SELECT ON SEQUENCE login_attempts_id_seq TO {role}")


def downgrade() -> None:
    op.drop_index("ix_login_attempts_key", table_name="login_attempts")
    op.drop_table("login_attempts")
    login_scope.drop(op.get_bind(), checkfirst=False)
