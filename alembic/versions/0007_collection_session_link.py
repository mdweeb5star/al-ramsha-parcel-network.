"""link scheduled collection sessions to collection batches"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0007_collection_session_link"
down_revision = "0006_station_sessions"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "station_sessions",
        sa.Column(
            "collection_batch_id",
            Uuid(),
            sa.ForeignKey("collection_batches.id", ondelete="RESTRICT"),
            unique=True,
        ),
    )
    op.add_column("parcels", sa.Column("special_handling_notes", sa.Text()))


def downgrade():
    op.drop_column("parcels", "special_handling_notes")
    op.drop_column("station_sessions", "collection_batch_id")
