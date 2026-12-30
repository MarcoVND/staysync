"""Remember the last accepted TOTP interval of each StaySync team member (HU-36).

A 6-digit code is valid for about 90 seconds (its interval and one on each side). Storing the interval
of the last accepted code lets the API refuse a second use of the same code. `staysync_platform`
already may update `platform_users`, so no new grant is needed.

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-30
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("platform_users", sa.Column("totp_last_timecode", sa.BigInteger(), nullable=True))


def downgrade() -> None:
    op.drop_column("platform_users", "totp_last_timecode")
