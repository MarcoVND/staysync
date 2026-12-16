"""The name of a room type is unique within the hotel without regard to letter case (HU-07).

Same change as `0004` for locations: `room_types` had `UNIQUE (hotel_id, name)`, which treats
«Doble» and «doble» as different names. It becomes the unique index `(hotel_id, lower(name))`.
The roles keep the grants they already have on the table.

Runs with the OWNER role, like every migration.

Revision ID: 0005
Revises: 0004
Create Date: 2026-12-15
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0005"
down_revision: str | None = "0004"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("room_types_hotel_id_name_key"), "room_types", type_="unique")
    op.create_index(
        "room_types_name_lower_uq", "room_types", ["hotel_id", sa.text("lower(name)")], unique=True
    )


def downgrade() -> None:
    op.drop_index("room_types_name_lower_uq", table_name="room_types")
    op.create_unique_constraint(
        op.f("room_types_hotel_id_name_key"), "room_types", ["hotel_id", "name"]
    )
