"""Guests are searched without regard to letter case or accents (HU-13).

The search compares `unaccent(full_name) ILIKE ...`, so «jose» finds «José» and «MUÑOZ» finds
«Muñoz». `unaccent` is a trusted extension of PostgreSQL: the OWNER role (the one that runs every
migration) may create it; the app role cannot and does not need to, it only calls the function.

Revision ID: 0009
Revises: 0008
Create Date: 2026-12-16
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0009"
down_revision: str | None = "0008"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.execute("CREATE EXTENSION IF NOT EXISTS unaccent")


def downgrade() -> None:
    op.execute("DROP EXTENSION IF EXISTS unaccent")
