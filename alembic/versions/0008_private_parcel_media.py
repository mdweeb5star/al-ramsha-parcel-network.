"""private parcel image evidence storage metadata"""

import uuid

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0008_private_parcel_media"
down_revision = "0007_collection_session_link"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "parcel_media",
        sa.Column("id", Uuid(), primary_key=True),
        sa.Column(
            "parcel_id",
            Uuid(),
            sa.ForeignKey("parcels.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "parcel_event_id", Uuid(), sa.ForeignKey("parcel_events.id", ondelete="SET NULL")
        ),
        sa.Column("storage_key", sa.String(500), nullable=False, unique=True),
        sa.Column("kind", sa.String(32), nullable=False),
        sa.Column("content_type", sa.String(40), nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("byte_size", sa.Integer(), nullable=False),
        sa.Column("description", sa.String(500)),
        sa.Column(
            "uploaded_by", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column(
            "captured_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()
        ),
    )
    op.create_index("ix_parcel_media_parcel_id", "parcel_media", ["parcel_id"])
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
                "id": uuid.UUID("09a78261-8830-4d5f-a003-000000000006"),
                "key": "parcel.media.upload",
                "description": "Upload private parcel photo evidence",
            }
        ],
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
            "WHERE r.key = 'platform_admin' AND p.key = 'parcel.media.upload'"
        )
    )


def downgrade():
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE key = 'parcel.media.upload')"
        )
    )
    op.execute(sa.text("DELETE FROM permissions WHERE key = 'parcel.media.upload'"))
    op.drop_index("ix_parcel_media_parcel_id", table_name="parcel_media")
    op.drop_table("parcel_media")
