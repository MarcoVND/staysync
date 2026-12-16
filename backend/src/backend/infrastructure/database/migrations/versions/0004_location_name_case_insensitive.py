"""The name of a location is unique within the hotel without regard to letter case (HU-06).

`locations` had `UNIQUE (hotel_id, name)`, which treats «Centro» and «centro» as different names.
It becomes the unique index `(hotel_id, lower(name))`, the same idea as `users_email_lower_uq`.
The roles keep the grants they already have on the table.

Runs with the OWNER role, like every migration.

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-15
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(op.f("locations_hotel_id_name_key"), "locations", type_="unique")
    op.create_index(
        "locations_name_lower_uq", "locations", ["hotel_id", sa.text("lower(name)")], unique=True
    )


def downgrade() -> None:
    op.drop_index("locations_name_lower_uq", table_name="locations")
    op.create_unique_constraint(
        op.f("locations_hotel_id_name_key"), "locations", ["hotel_id", "name"]
    )
