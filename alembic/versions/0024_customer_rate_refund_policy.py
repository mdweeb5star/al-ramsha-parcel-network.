"""manager approval for full refunds and active city/zone customer rates"""

import sqlalchemy as sa

from alembic import op

revision = "0024_customer_rate_refund_policy"
down_revision = "0023_administration_api"
branch_labels = None
depends_on = None


def upgrade():
    # Finance managers may request/approve exact journal reversals. The service
    # still enforces maker/checker, and posting remains separately permissioned.
    op.execute(
        sa.text("""
        INSERT INTO permissions (id, key, description)
        VALUES ('09a78261-8830-4d5f-a019-000000000601', 'finance.reverse',
                'Request or approve exact full journal reversals')
        ON CONFLICT (key) DO NOTHING
        """)
    )
    op.execute(
        sa.text("""
        INSERT INTO role_permissions (role_id, permission_id)
        SELECT r.id, p.id FROM roles r CROSS JOIN permissions p
        WHERE r.key = 'finance_manager' AND p.key = 'finance.reverse'
        ON CONFLICT (role_id, permission_id) DO NOTHING
        """)
    )


def downgrade():
    op.execute(sa.text("""
        DELETE FROM role_permissions
        WHERE role_id IN (SELECT id FROM roles WHERE key = 'finance_manager')
          AND permission_id IN (SELECT id FROM permissions WHERE key = 'finance.reverse')
    """))
