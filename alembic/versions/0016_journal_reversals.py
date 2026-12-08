"""add checker-controlled full journal reversals"""

import uuid

import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

from alembic import op

revision = "0016_journal_reversals"
down_revision = "0015_finance_manager_payout"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "journal_reversals",
        sa.Column("id", postgresql.UUID(as_uuid=True), primary_key=True),
        sa.Column(
            "source_journal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("financial_journals.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("reason", sa.String(500), nullable=False),
        sa.Column("status", sa.String(20), nullable=False, server_default="draft"),
        sa.Column(
            "created_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column(
            "approved_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
        ),
        sa.Column(
            "posted_by",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
        ),
        sa.Column("payment_reference", sa.String(120)),
        sa.Column(
            "reversal_journal_id",
            postgresql.UUID(as_uuid=True),
            sa.ForeignKey("financial_journals.id", ondelete="RESTRICT"),
        ),
        sa.Column("approved_at", sa.DateTime(timezone=True)),
        sa.Column("posted_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint("source_journal_id", name="uq_journal_reversal_source"),
        sa.UniqueConstraint("reversal_journal_id", name="uq_journal_reversal_posting"),
        sa.CheckConstraint(
            "status IN ('draft', 'approved', 'posted')", name="ck_journal_reversal_status"
        ),
    )
    op.get_bind().execute(
        sa.text(
            "INSERT INTO permissions (id, key, description) "
            "VALUES (:id, 'finance.reverse', 'Propose and approve exact journal reversals') "
            "ON CONFLICT (key) DO NOTHING"
        ),
        {"id": uuid.uuid4()},
    )
    op.execute(
        "INSERT INTO role_permissions (role_id, permission_id) "
        "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
        "WHERE r.key IN ('platform_admin', 'admin', 'finance_manager') "
        "AND p.key = 'finance.reverse' "
        "ON CONFLICT (role_id, permission_id) DO NOTHING"
    )


def downgrade():
    op.drop_table("journal_reversals")
    op.execute(
        "DELETE FROM role_permissions WHERE permission_id IN "
        "(SELECT id FROM permissions WHERE key = 'finance.reverse')"
    )
    op.execute("DELETE FROM permissions WHERE key = 'finance.reverse'")
