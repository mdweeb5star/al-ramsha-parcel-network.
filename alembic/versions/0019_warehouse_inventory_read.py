"""add station-scoped warehouse inventory reads"""

import sqlalchemy as sa

from alembic import op

revision = "0019_warehouse_inventory_read"
down_revision = "0018_password_reset_tokens"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(
        sa.text(
            "INSERT INTO roles (id, key, name) VALUES "
            "('09a78261-8830-4d5f-a019-000000000101', 'warehouse_employee', 'Warehouse Employee'), "
            "('09a78261-8830-4d5f-a019-000000000102', 'warehouse_manager', 'Warehouse Manager') "
            "ON CONFLICT (key) DO NOTHING"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO permissions (id, key, description) VALUES "
            "('09a78261-8830-4d5f-a019-000000000001', 'warehouse.inventory.read', "
            "'Read current station warehouse inventory'), "
            "('09a78261-8830-4d5f-a019-000000000002', 'warehouse.inventory.network.read', "
            "'Read warehouse inventory across stations') "
            "ON CONFLICT (key) DO NOTHING"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
            "WHERE r.key IN ('platform_admin', 'warehouse_manager', 'warehouse_employee') "
            "AND p.key IN ('warehouse.inventory.read', 'collection.manage', "
            "'warehouse.receive', 'warehouse.sort', 'manifest.manage', 'manifest.read') "
            "ON CONFLICT (role_id, permission_id) DO NOTHING"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
            "WHERE r.key = 'platform_admin' AND p.key = 'warehouse.inventory.network.read' "
            "ON CONFLICT (role_id, permission_id) DO NOTHING"
        )
    )


def downgrade():
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "('09a78261-8830-4d5f-a019-000000000001', "
            "'09a78261-8830-4d5f-a019-000000000002')"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM permissions WHERE id IN "
            "('09a78261-8830-4d5f-a019-000000000001', "
            "'09a78261-8830-4d5f-a019-000000000002')"
        )
    )
    op.execute(
        sa.text(
            "DELETE FROM roles WHERE id IN "
            "('09a78261-8830-4d5f-a019-000000000101', "
            "'09a78261-8830-4d5f-a019-000000000102')"
        )
    )
