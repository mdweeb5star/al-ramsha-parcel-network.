"""link warehouse manifest variance to manager support escalation"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0025_manifest_variance_escalation"
down_revision = "0024_customer_rate_refund_policy"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "warehouse_manifests",
        sa.Column("variance_ticket_id", Uuid(), nullable=True),
    )
    op.create_foreign_key(
        "fk_warehouse_manifests_variance_ticket_id_support_tickets",
        "warehouse_manifests",
        "support_tickets",
        ["variance_ticket_id"],
        ["id"],
        ondelete="SET NULL",
    )


def downgrade():
    op.drop_constraint(
        "fk_warehouse_manifests_variance_ticket_id_support_tickets",
        "warehouse_manifests",
        type_="foreignkey",
    )
    op.drop_column("warehouse_manifests", "variance_ticket_id")
