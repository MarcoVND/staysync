"""The notice «Falla reportada» keeps its report, so that it can open it (HU-46).

It only kept the room. The notices saved before stay without report and open the list of reports. The
unique `(hotel_id, id)` is the target of the composite foreign key: a notice cannot point to a report of
another hotel. The grants are on the whole tables, so no new one is needed.

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-31
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

REPORT_KEY = "maintenance_reports_hotel_id_id_key"
NOTICE_REPORT_FK = "staff_notifications_hotel_id_maintenance_report_id_fkey"


def upgrade() -> None:
    op.create_unique_constraint(REPORT_KEY, "maintenance_reports", ["hotel_id", "id"])
    op.add_column(
        "staff_notifications", sa.Column("maintenance_report_id", sa.BigInteger(), nullable=True)
    )
    op.create_foreign_key(
        NOTICE_REPORT_FK,
        "staff_notifications",
        "maintenance_reports",
        ["hotel_id", "maintenance_report_id"],
        ["hotel_id", "id"],
    )


def downgrade() -> None:
    op.drop_constraint(NOTICE_REPORT_FK, "staff_notifications", type_="foreignkey")
    op.drop_column("staff_notifications", "maintenance_report_id")
    op.drop_constraint(REPORT_KEY, "maintenance_reports", type_="unique")
