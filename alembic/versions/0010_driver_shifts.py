"""add auditable driver shifts for the Driver Android app"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0010_driver_shifts"
down_revision = "0009_event_context_links"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "driver_shifts",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "driver_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "station_id", Uuid(), sa.ForeignKey("stations.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("start_client_event_id", Uuid(), nullable=False),
        sa.Column("end_client_event_id", Uuid()),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("ended_at", sa.DateTime(timezone=True)),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.UniqueConstraint("start_client_event_id", name="uq_driver_shift_start_event"),
        sa.UniqueConstraint("end_client_event_id", name="uq_driver_shift_end_event"),
    )
    op.create_index(
        "uq_driver_active_shift",
        "driver_shifts",
        ["driver_id"],
        unique=True,
        postgresql_where=sa.text("ended_at IS NULL"),
        sqlite_where=sa.text("ended_at IS NULL"),
    )


def downgrade():
    op.drop_index("uq_driver_active_shift", table_name="driver_shifts")
    op.drop_table("driver_shifts")
