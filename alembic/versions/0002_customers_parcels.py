"""customers, parcels and immutable parcel events"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0002_customers_parcels"
down_revision = "0001_identity_access"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "customers",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("name", sa.String(160), nullable=False),
        sa.Column("phone", sa.String(40)),
        sa.Column("email", sa.String(320)),
        sa.Column("address_text", sa.Text()),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "parcels",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("tracking_number", sa.String(64), nullable=False),
        sa.Column(
            "sender_id", Uuid(), sa.ForeignKey("customers.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "recipient_id",
            Uuid(),
            sa.ForeignKey("customers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "origin_station_id",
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
        sa.Column("status", sa.String(40), nullable=False, server_default="registered"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("tracking_number", name="uq_parcels_tracking_number"),
    )
    op.create_table(
        "parcel_events",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("client_event_id", Uuid(), nullable=False),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "actor_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("station_id", Uuid(), sa.ForeignKey("stations.id", ondelete="RESTRICT")),
        sa.Column("from_status", sa.String(40)),
        sa.Column("to_status", sa.String(40), nullable=False),
        sa.Column("reason", sa.String(500)),
        sa.Column(
            "recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("client_event_id", name="uq_parcel_events_client_event_id"),
    )
    op.create_index("ix_parcel_events_parcel_id", "parcel_events", ["parcel_id"])


def downgrade():
    op.drop_index("ix_parcel_events_parcel_id", table_name="parcel_events")
    op.drop_table("parcel_events")
    op.drop_table("parcels")
    op.drop_table("customers")
