"""retain invoice breakdowns and allow managers to execute approved payouts"""

from alembic import op

revision = "0015_finance_manager_payout"
down_revision = "0014_finance_vouchers"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        "UPDATE subscription_invoices "
        "SET subscription_fee_minor = amount_minor, home_delivery_fees_minor = 0 "
        "WHERE subscription_fee_minor = 0 AND home_delivery_fees_minor = 0 AND amount_minor > 0"
    )
    op.execute(
        "INSERT INTO role_permissions (role_id, permission_id) "
        "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
        "WHERE r.key = 'finance_manager' AND p.key = 'finance.post' "
        "ON CONFLICT (role_id, permission_id) DO NOTHING"
    )


def downgrade():
    op.execute(
        "DELETE FROM role_permissions WHERE role_id IN "
        "(SELECT id FROM roles WHERE key = 'finance_manager') AND permission_id IN "
        "(SELECT id FROM permissions WHERE key = 'finance.post')"
    )
