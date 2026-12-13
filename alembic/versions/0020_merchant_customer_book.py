"""add tenant-scoped merchant customer contacts"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0020_merchant_customer_book"
down_revision = "0019_warehouse_inventory_read"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        sa.text(
            "INSERT INTO roles (id, key, name) VALUES "
            "('09a78261-8830-4d5f-a019-000000000201', 'merchant_user', 'Merchant User') "
            "ON CONFLICT (key) DO NOTHING"
        )
    )
    op.execute(
        sa.text(
            """
            INSERT INTO permissions (id, key, description) VALUES
              ('09a78261-8830-4d5f-a019-000000000211',
               'customer.create', 'Create customer records'),
              ('09a78261-8830-4d5f-a019-000000000212',
               'customer.read', 'Read merchant customer records'),
              ('09a78261-8830-4d5f-a019-000000000213',
               'parcel.create', 'Register merchant parcels'),
              ('09a78261-8830-4d5f-a019-000000000214',
               'parcel.read', 'Read merchant parcels')
            ON CONFLICT (key) DO NOTHING
            """
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
            "WHERE r.key = 'merchant_user' AND p.key IN "
            "('customer.create', 'customer.read', 'parcel.create', 'parcel.read') "
            "ON CONFLICT (role_id, permission_id) DO NOTHING"
        )
    )
    op.create_table(
        "merchant_customer_links",
        sa.Column(
            "merchant_id",
            Uuid(),
            sa.ForeignKey("merchants.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "customer_id",
            Uuid(),
            sa.ForeignKey("customers.id", ondelete="CASCADE"),
            primary_key=True,
        ),
    )
    op.create_index(
        "ix_merchant_customer_links_customer_id",
        "merchant_customer_links",
        ["customer_id"],
    )


def downgrade():
    op.drop_index(
        "ix_merchant_customer_links_customer_id",
        table_name="merchant_customer_links",
    )
    op.drop_table("merchant_customer_links")
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE role_id = "
            "'09a78261-8830-4d5f-a019-000000000201'"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM roles WHERE id = '09a78261-8830-4d5f-a019-000000000201'"
        )
    )
