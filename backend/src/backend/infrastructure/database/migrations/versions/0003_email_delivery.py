"""Email delivery (TEC-08): retries, schedule of the next attempt and the data of the template.

`email_notifications` was already the queue; the worker needs three more things:

- `attempt_count`: retries already used (0 to 3). After the third retry fails, the email is `failed`.
- `next_attempt_at`: when the next try may run; null means as soon as possible (or `scheduled_for`).
- `template_data`: the variables of the template (guest name, dates, link). The secret ones (reset
  and setup links) are removed by the worker once the email is `sent` or `failed`.

The partial index serves the worker's query: due emails of a hotel, oldest first. The roles keep
the grants they already have on the table (the app role reads and updates it).

Runs with the OWNER role, like every migration.

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-15
"""
from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0003"
down_revision: str | None = "0002"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "email_notifications",
        sa.Column("attempt_count", sa.SmallInteger(), server_default=sa.text("0"), nullable=False),
    )
    op.add_column(
        "email_notifications", sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column(
        "email_notifications",
        sa.Column(
            "template_data",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.create_check_constraint(
        op.f("email_notifications_attempt_count_range"),
        "email_notifications",
        "attempt_count BETWEEN 0 AND 3",
    )
    op.create_index(
        "ix_email_notifications_due",
        "email_notifications",
        ["hotel_id", sa.text("coalesce(next_attempt_at, scheduled_for, created_at)")],
        postgresql_where=sa.text("status = 'queued'"),
    )


def downgrade() -> None:
    op.drop_index("ix_email_notifications_due", table_name="email_notifications")
    op.drop_constraint(
        op.f("email_notifications_attempt_count_range"), "email_notifications", type_="check"
    )
    op.drop_column("email_notifications", "template_data")
    op.drop_column("email_notifications", "next_attempt_at")
    op.drop_column("email_notifications", "attempt_count")
