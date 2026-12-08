"""driver delivery runs, delivery attempts, and customer return authorization"""

import uuid

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0004_driver_operations"
down_revision = "0003_station_warehouse"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "delivery_runs",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column("code", sa.String(64), nullable=False, unique=True),
        sa.Column(
            "station_id", Uuid(), sa.ForeignKey("stations.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "driver_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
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
        sa.Column("completed_at", sa.DateTime(timezone=True)),
    )
    op.create_table(
        "delivery_run_parcels",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "run_id", Uuid(), sa.ForeignKey("delivery_runs.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "added_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.UniqueConstraint("run_id", "parcel_id", name="uq_delivery_run_parcel"),
    )
    op.create_table(
        "delivery_attempts",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "run_id", Uuid(), sa.ForeignKey("delivery_runs.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "parcel_id", Uuid(), sa.ForeignKey("parcels.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "driver_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("attempt_number", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(16), nullable=False, server_default="in_progress"),
        sa.Column("client_event_id", Uuid(), unique=True),
        sa.Column("failure_reason", sa.String(32)),
        sa.Column("notes", sa.Text()),
        sa.Column("proof_qr_digest", sa.String(64)),
        sa.Column(
            "started_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True)),
        sa.UniqueConstraint(
            "parcel_id", "attempt_number", name="uq_delivery_parcel_attempt_number"
        ),
    )
    op.create_table(
        "return_authorizations",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "parcel_id",
            Uuid(),
            sa.ForeignKey("parcels.id", ondelete="RESTRICT"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "customer_id",
            Uuid(),
            sa.ForeignKey("customers.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "recorded_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("client_event_id", Uuid(), nullable=False, unique=True),
        sa.Column("dispatch_client_event_id", Uuid(), unique=True),
        sa.Column("notes", sa.Text()),
        sa.Column(
            "authorized_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column("dispatched_at", sa.DateTime(timezone=True)),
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
                "id": uuid.UUID("09a78261-8830-4d5f-a002-000000000001"),
                "key": "delivery.manage",
                "description": "Plan and dispatch driver delivery runs",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a002-000000000002"),
                "key": "delivery.operate",
                "description": "Record assigned driver delivery attempts",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a002-000000000003"),
                "key": "return.record",
                "description": "Record customer return authorization",
            },
            {
                "id": uuid.UUID("09a78261-8830-4d5f-a002-000000000004"),
                "key": "return.dispatch",
                "description": "Dispatch customer-authorized returns",
            },
        ],
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
            "WHERE r.key = 'platform_admin' AND p.key IN "
            "('delivery.manage', 'delivery.operate', 'return.record', 'return.dispatch')"
        )
    )


def downgrade():
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE key IN "
            "('delivery.manage', 'delivery.operate', 'return.record', 'return.dispatch'))"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM permissions WHERE key IN "
            "('delivery.manage', 'delivery.operate', 'return.record', 'return.dispatch')"
        )
    )
    op.drop_table("return_authorizations")
    op.drop_table("delivery_attempts")
    op.drop_table("delivery_run_parcels")
    op.drop_table("delivery_runs")
