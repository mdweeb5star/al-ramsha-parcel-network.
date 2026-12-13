"""add requester scoped support tickets and manager triage"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0022_support_ticket_workflows"
down_revision = "0021_verified_customer_accounts"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "support_tickets",
        sa.Column("id", Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "requester_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("subject", sa.String(160), nullable=False),
        sa.Column("priority", sa.String(16), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("escalation_due_at", sa.DateTime(timezone=True)),
        sa.Column("escalated_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("priority IN ('standard', 'urgent')", name="ck_support_ticket_priority"),
        sa.CheckConstraint(
            "status IN ('open', 'in_progress', 'resolved', 'closed')",
            name="ck_support_ticket_status",
        ),
    )
    op.create_index("ix_support_tickets_requester_id", "support_tickets", ["requester_id"])
    op.create_table(
        "support_messages",
        sa.Column("id", Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "ticket_id",
            Uuid(),
            sa.ForeignKey("support_tickets.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "author_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT"), nullable=False
        ),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index("ix_support_messages_ticket_id", "support_messages", ["ticket_id"])
    op.execute(
        sa.text("""
        INSERT INTO roles (id, key, name) VALUES
          ('09a78261-8830-4d5f-a019-000000000401', 'customer_support', 'Customer Support')
        ON CONFLICT (key) DO NOTHING
    """)
    )
    op.execute(
        sa.text("""
        INSERT INTO permissions (id, key, description) VALUES
          ('09a78261-8830-4d5f-a019-000000000411', 'support.ticket.create',
           'Create and follow own support tickets'),
          ('09a78261-8830-4d5f-a019-000000000412', 'support.ticket.manage',
           'Read and manage all support tickets')
        ON CONFLICT (key) DO NOTHING
    """)
    )
    op.execute(
        sa.text("""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
        WHERE (r.key IN ('individual_customer', 'merchant_user')
               AND p.key = 'support.ticket.create')
           OR (r.key IN ('customer_support', 'platform_admin', 'admin')
               AND p.key = 'support.ticket.manage')
        ON CONFLICT (role_id, permission_id) DO NOTHING
    """)
    )


def downgrade():
    op.execute(
        sa.text("""
        DELETE FROM role_permissions WHERE permission_id IN
        (SELECT id FROM permissions WHERE key IN ('support.ticket.create', 'support.ticket.manage'))
    """)
    )
    op.execute(sa.text("DELETE FROM roles WHERE id = '09a78261-8830-4d5f-a019-000000000401'"))
    op.execute(
        sa.text(
            "DELETE FROM permissions WHERE key IN "
            "('support.ticket.create', 'support.ticket.manage')"
        )
    )
    op.drop_index("ix_support_messages_ticket_id", table_name="support_messages")
    op.drop_table("support_messages")
    op.drop_index("ix_support_tickets_requester_id", table_name="support_tickets")
    op.drop_table("support_tickets")
