"""scheduled station operations and destination readiness scans"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0006_station_sessions"
down_revision = "0005_network_master_data"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "warehouse_manifests",
        sa.Column("dispatched_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
    )
    op.add_column(
        "warehouse_manifests",
        sa.Column("received_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
    )
    op.create_table(
        "station_sessions",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False),
        sa.Column(
            "station_id", Uuid(), sa.ForeignKey("stations.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "schedule_id",
            Uuid(),
            sa.ForeignKey("station_schedules.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("service_date", sa.Date(), nullable=False),
        sa.Column("kind", sa.String(20), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column(
            "created_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "opened_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("code", name="uq_station_session_code"),
        sa.UniqueConstraint(
            "schedule_id", "service_date", "kind", name="uq_station_session_schedule_day_kind"
        ),
    )
    op.create_table(
        "station_session_scans",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "session_id",
            Uuid(),
            sa.ForeignKey("station_sessions.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("client_event_id", Uuid(), nullable=False),
        sa.Column(
            "actor_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("action", sa.String(24), nullable=False),
        sa.Column(
            "scanned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("session_id", "parcel_id", name="uq_station_session_parcel"),
        sa.UniqueConstraint("client_event_id", name="uq_station_session_scan_event"),
    )
    op.create_table(
        "dispatch_containers",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column("container_type", sa.String(16), nullable=False),
        sa.Column(
            "source_station_id",
            Uuid(),
            sa.ForeignKey("stations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "destination_station_id",
            Uuid(),
            sa.ForeignKey("stations.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "manifest_id",
            Uuid(),
            sa.ForeignKey("warehouse_manifests.id", ondelete="RESTRICT"),
        ),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column(
            "created_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("sealed_at", sa.DateTime(timezone=True)),
        sa.Column("sealed_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("dispatched_at", sa.DateTime(timezone=True)),
        sa.Column("dispatched_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("received_at", sa.DateTime(timezone=True)),
        sa.Column("received_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
    )
    op.create_table(
        "dispatch_container_items",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "container_id",
            Uuid(),
            sa.ForeignKey("dispatch_containers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("client_event_id", Uuid(), nullable=False),
        sa.Column(
            "actor_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "added_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("container_id", "parcel_id", name="uq_dispatch_container_parcel"),
        sa.UniqueConstraint("client_event_id", name="uq_dispatch_container_scan_event"),
    )
    op.create_table(
        "customer_pickup_qr_proofs",
        sa.Column(
            "parcel_id",
            Uuid(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("token_digest", sa.String(64), nullable=False),
        sa.Column(
            "generated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("consumed_at", sa.DateTime(timezone=True)),
        sa.Column("consumed_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column(
            "consumed_session_id",
            Uuid(),
            sa.ForeignKey("station_sessions.id", ondelete="RESTRICT"),
        ),
        sa.Column("consumed_event_id", Uuid(), unique=True),
    )


def downgrade():
    op.drop_table("customer_pickup_qr_proofs")
    op.drop_table("dispatch_container_items")
    op.drop_table("dispatch_containers")
    op.drop_table("station_session_scans")
    op.drop_table("station_sessions")
    op.drop_column("warehouse_manifests", "received_by")
    op.drop_column("warehouse_manifests", "dispatched_by")
