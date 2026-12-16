"""The code of a room is unique within its location without regard to letter case (HU-08).

`rooms` had `UNIQUE (location_id, code)`, which treats «Suite» and «suite» as different codes.
It becomes the unique index `(location_id, lower(code))`. `location_id` is unique across the
whole database, so `hotel_id` is not needed. The roles keep the grants they already have.

Runs with the OWNER role, like every migration.

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-15
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("rooms_location_id_code_key"), "rooms", type_="unique")
    op.create_index(
        "rooms_code_lower_uq", "rooms", ["location_id", sa.text("lower(code)")], unique=True
    )


def downgrade() -> None:
    op.drop_index("rooms_code_lower_uq", table_name="rooms")
    op.create_unique_constraint(
        op.f("rooms_location_id_code_key"), "rooms", ["location_id", "code"]
    )
