"""link parcel lifecycle events to sessions, batches, and manifests"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0009_event_context_links"
down_revision = "0008_private_parcel_media"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("parcel_events", sa.Column("collection_batch_id", Uuid(), nullable=True))
    op.add_column("parcel_events", sa.Column("station_session_id", Uuid(), nullable=True))
    op.add_column("parcel_events", sa.Column("manifest_id", Uuid(), nullable=True))
    op.create_foreign_key(
        "fk_parcel_events_collection_batch_id",
        "parcel_events",
        "collection_batches",
        ["collection_batch_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_parcel_events_station_session_id",
        "parcel_events",
        "station_sessions",
        ["station_session_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_foreign_key(
        "fk_parcel_events_manifest_id",
        "parcel_events",
        "warehouse_manifests",
        ["manifest_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(
        "ix_parcel_events_collection_batch_id", "parcel_events", ["collection_batch_id"]
    )
    op.create_index(
        "ix_parcel_events_station_session_id", "parcel_events", ["station_session_id"]
    )
    op.create_index("ix_parcel_events_manifest_id", "parcel_events", ["manifest_id"])


def downgrade():
    op.drop_index("ix_parcel_events_manifest_id", table_name="parcel_events")
    op.drop_index("ix_parcel_events_station_session_id", table_name="parcel_events")
    op.drop_index("ix_parcel_events_collection_batch_id", table_name="parcel_events")
    op.drop_constraint("fk_parcel_events_manifest_id", "parcel_events", type_="foreignkey")
    op.drop_constraint("fk_parcel_events_station_session_id", "parcel_events", type_="foreignkey")
    op.drop_constraint("fk_parcel_events_collection_batch_id", "parcel_events", type_="foreignkey")
    op.drop_column("parcel_events", "manifest_id")
    op.drop_column("parcel_events", "station_session_id")
    op.drop_column("parcel_events", "collection_batch_id")
