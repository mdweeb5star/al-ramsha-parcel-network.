"""add audited user and permission administration APIs"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0023_administration_api"
down_revision = "0022_support_ticket_workflows"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "administrative_audit_events",
        sa.Column("id", Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "actor_id",
            Uuid(),
            sa.ForeignKey("users.id", ondelete="RESTRICT"),
            nullable=False,
        ),
        sa.Column("target_user_id", Uuid(), sa.ForeignKey("users.id", ondelete="RESTRICT")),
        sa.Column("action", sa.String(80), nullable=False),
        sa.Column("details", sa.JSON(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )
    op.create_index(
        "ix_administrative_audit_events_actor_id",
        "administrative_audit_events",
        ["actor_id"],
    )
    op.create_index(
        "ix_administrative_audit_events_target_user_id",
        "administrative_audit_events",
        ["target_user_id"],
    )
    op.create_index(
        "ix_administrative_audit_events_created_at",
        "administrative_audit_events",
        ["created_at"],
    )
    op.execute(
        sa.text("""
        INSERT INTO permissions (id, key, description) VALUES
          ('09a78261-8830-4d5f-a019-000000000501', 'user.read', 'List users'),
          ('09a78261-8830-4d5f-a019-000000000502', 'user.manage', 'Manage users'),
          ('09a78261-8830-4d5f-a019-000000000503', 'role.read', 'Read roles'),
          ('09a78261-8830-4d5f-a019-000000000504', 'role.manage', 'Manage role permissions')
        ON CONFLICT (key) DO NOTHING
        """)
    )
    op.execute(
        sa.text("""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
        WHERE r.key IN ('platform_admin', 'admin')
          AND p.key IN ('user.read', 'user.manage', 'role.read', 'role.manage')
        ON CONFLICT (role_id, permission_id) DO NOTHING
        """)
    )


def downgrade():
    op.execute(
        sa.text("""
        DELETE FROM role_permissions
        WHERE permission_id IN (
          SELECT id FROM permissions
          WHERE key IN ('user.read', 'user.manage', 'role.read', 'role.manage')
        )
        """)
    )
    op.execute(
        sa.text("""
        DELETE FROM permissions
        WHERE key IN ('user.read', 'user.manage', 'role.read', 'role.manage')
        """)
    )
    op.drop_index(
        "ix_administrative_audit_events_created_at",
        table_name="administrative_audit_events",
    )
    op.drop_index(
        "ix_administrative_audit_events_target_user_id",
        table_name="administrative_audit_events",
    )
    op.drop_index(
        "ix_administrative_audit_events_actor_id",
        table_name="administrative_audit_events",
    )
    op.drop_table("administrative_audit_events")
