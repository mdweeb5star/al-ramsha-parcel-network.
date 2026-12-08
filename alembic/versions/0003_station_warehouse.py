"""station collection, warehouse sorting and dispatch manifests"""

import uuid

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0003_station_warehouse"
down_revision = "0002_customers_parcels"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "collection_batches",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "station_id", Uuid(), sa.ForeignKey("stations.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "created_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("status", sa.String(16), nullable=False, server_default="open"),
        sa.Column(
            "opened_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("closed_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "collection_batch_items",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "batch_id",
            Uuid(),
            sa.ForeignKey("collection_batches.id", ondelete="CASCADE"),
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
            "scanned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("batch_id", "parcel_id", name="uq_collection_batch_parcel"),
        sa.UniqueConstraint("client_event_id", name="uq_collection_item_client_event"),
    )
    op.create_table(
        "warehouse_sort_scans",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("client_event_id", Uuid(), nullable=False, unique=True),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "station_id", Uuid(), sa.ForeignKey("stations.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("lane", sa.String(80)),
        sa.Column(
            "actor_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "scanned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_table(
        "warehouse_manifests",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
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
            "created_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("status", sa.String(16), nullable=False, server_default="draft"),
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("dispatch_client_event_id", Uuid(), unique=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("dispatched_at", sa.DateTime(timezone=True)),
        sa.Column("received_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "warehouse_manifest_items",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "manifest_id",
            Uuid(),
            sa.ForeignKey("warehouse_manifests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "added_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("manifest_id", "parcel_id", name="uq_warehouse_manifest_parcel"),
    )
    op.create_table(
        "warehouse_scans",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("client_event_id", Uuid(), nullable=False, unique=True),
        sa.Column(
            "manifest_id", Uuid(), sa.ForeignKey("warehouse_manifests.id", ondelete="CASCADE")
        ),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "station_id", Uuid(), sa.ForeignKey("stations.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "actor_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("outcome", sa.String(16), nullable=False),
        sa.Column("condition", sa.String(16), nullable=False, server_default="normal"),
        sa.Column(
            "scanned_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("manifest_id", "parcel_id", name="uq_warehouse_scan_manifest_parcel"),
    )
    op.create_table(
        "manifest_variances",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "manifest_id",
            Uuid(),
            sa.ForeignKey("warehouse_manifests.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("kind", sa.String(16), nullable=False),
        sa.Column(
            "recorded_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("manifest_id", "parcel_id", "kind", name="uq_manifest_variance"),
    )

    permission_rows = sa.table(
        "permissions",
        sa.column("id", Uuid()),
        sa.column("key", sa.String()),
        sa.column("description", sa.String()),
    )
    op.bulk_insert(
        permission_rows,
        [
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a001-000000000001"),
                "key": "collection.manage",
                "description": "Manage station collection batches",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a001-000000000002"),
                "key": "warehouse.receive",
                "description": "Receive parcels at stations",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a001-000000000003"),
                "key": "warehouse.sort",
                "description": "Sort parcels at stations",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a001-000000000004"),
                "key": "manifest.manage",
                "description": "Create and dispatch warehouse manifests",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a001-000000000005"),
                "key": "manifest.read",
                "description": "Read warehouse manifests and variances",
            },
        ],
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
            "WHERE r.key = 'platform_admin' AND p.key IN "
            "('collection.manage', 'warehouse.receive', 'warehouse.sort', "
            "'manifest.manage', 'manifest.read')"
        )
    )


def downgrade():
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE key IN "
            "('collection.manage', 'warehouse.receive', 'warehouse.sort', "
            "'manifest.manage', 'manifest.read'))"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM permissions WHERE key IN "
            "('collection.manage', 'warehouse.receive', 'warehouse.sort', "
            "'manifest.manage', 'manifest.read')"
        )
    )
    op.drop_table("manifest_variances")
    op.drop_table("warehouse_scans")
    op.drop_table("warehouse_manifest_items")
    op.drop_table("warehouse_manifests")
    op.drop_table("warehouse_sort_scans")
    op.drop_table("collection_batch_items")
    op.drop_table("collection_batches")
