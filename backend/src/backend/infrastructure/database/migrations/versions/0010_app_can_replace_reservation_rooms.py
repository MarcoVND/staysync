"""The app role may delete the rooms of a reservation, to replace its stay (HU-15).

Modifying the dates, rooms or people of a reservation swaps its `reservation_rooms` (and, in
cascade, its frozen nights) for the new ones in a single transaction. A released row (`released_at`)
is not an option: it means «cancelled, no-show or expired», and the account view and the detail
would keep counting its dates. The previous stay is kept in the audit log (`reservation_modified`).

Only `staysync_app` gets the grant (row-level security still limits it to its hotel); the platform
role stays read only. Runs with the OWNER role, like every migration.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-16
"""
from collections.abc import Sequence

from alembic import op

revision: str = "0010"
down_revision: str | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

APP_ROLE = "staysync_app"


def upgrade() -> None:
    op.execute(f"GRANT DELETE ON reservation_rooms TO {APP_ROLE}")


def downgrade() -> None:
    op.execute(f"REVOKE DELETE ON reservation_rooms FROM {APP_ROLE}")
