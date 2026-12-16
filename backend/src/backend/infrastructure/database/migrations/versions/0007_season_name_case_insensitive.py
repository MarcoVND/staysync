"""The name of a season is unique within the hotel without regard to letter case (HU-10).

`seasons` had no unique name. The unique index `(hotel_id, lower(name))` makes «Semana Santa» and
«semana santa» the same name, like the locations (`0004`) and the room types (`0005`). The roles
keep the grants they already have on the table.

Runs with the OWNER role, like every migration.

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-15
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "seasons_name_lower_uq", "seasons", ["hotel_id", sa.text("lower(name)")], unique=True
    )


def downgrade() -> None:
    op.drop_index("seasons_name_lower_uq", table_name="seasons")
