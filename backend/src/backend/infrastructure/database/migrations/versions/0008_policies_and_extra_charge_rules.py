"""The hold time is above zero and the names of the extra charges ignore letter case (HU-11).

- `hotel_settings.hold_hours` was checked `>= 0`; a hold of zero hours would expire at once, so the
  rule becomes `> 0` (the default is 24, so no row breaks it).
- `extra_charge_types` had `UNIQUE (hotel_id, name)`, which treats «Mascota» and «mascota» as
  different names. It becomes the unique index `(hotel_id, lower(name))`, like the locations
  (`0004`), the room types (`0005`) and the seasons (`0007`). `UNIQUE (hotel_id, system_code)` stays.

The roles keep the grants they already have on both tables. `provision_hotel()` needs no change:
it already creates the default policies and the four initial charges.

Runs with the OWNER role, like every migration.

Revision ID: 0008
Revises: 0007
Create Date: 2026-12-15
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0008"
down_revision: str | None = "0007"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.drop_constraint(
        op.f("hotel_settings_hold_hours_non_negative"), "hotel_settings", type_="check"
    )
    op.create_check_constraint(
        op.f("hotel_settings_hold_hours_positive"), "hotel_settings", "hold_hours > 0"
    )
    op.drop_constraint(
        op.f("extra_charge_types_hotel_id_name_key"), "extra_charge_types", type_="unique"
    )
    op.create_index(
        "extra_charge_types_name_lower_uq",
        "extra_charge_types",
        ["hotel_id", sa.text("lower(name)")],
        unique=True,
    )


def downgrade() -> None:
    op.drop_index("extra_charge_types_name_lower_uq", table_name="extra_charge_types")
    op.create_unique_constraint(
        op.f("extra_charge_types_hotel_id_name_key"), "extra_charge_types", ["hotel_id", "name"]
    )
    op.drop_constraint(op.f("hotel_settings_hold_hours_positive"), "hotel_settings", type_="check")
    op.create_check_constraint(
        op.f("hotel_settings_hold_hours_non_negative"), "hotel_settings", "hold_hours >= 0"
    )
