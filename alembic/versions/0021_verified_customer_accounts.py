"""link customer logins to pre-existing, email-verified customer records"""

import sqlalchemy as sa
from sqlalchemy import Uuid

from alembic import op

revision = "0021_verified_customer_accounts"
down_revision = "0020_merchant_customer_book"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "users",
        sa.Column(
            "customer_id",
            Uuid(),
            sa.ForeignKey("customers.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.create_unique_constraint("uq_users_customer_id", "users", ["customer_id"])
    op.create_table(
        "customer_account_verification_tokens",
        sa.Column("id", Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "customer_id",
            Uuid(),
            sa.ForeignKey("customers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("email", sa.String(length=320), nullable=False),
        sa.Column("full_name", sa.String(length=160), nullable=False),
        sa.Column("password_hash", sa.String(length=255), nullable=False),
        sa.Column("token_hash", sa.String(length=64), nullable=False, unique=True),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("used_at", sa.DateTime(timezone=True)),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index(
        "ix_customer_account_verification_tokens_customer_id",
        "customer_account_verification_tokens",
        ["customer_id"],
    )
    op.execute(
        sa.text(
            "INSERT INTO roles (id, key, name) VALUES "
            "('09a78261-8830-4d5f-a019-000000000301', 'individual_customer', "
            "'Individual Customer') "
            "ON CONFLICT (key) DO NOTHING"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO permissions (id, key, description) VALUES "
            "('09a78261-8830-4d5f-a019-000000000311', 'customer.self.read', "
            "'Read parcels linked to the signed-in customer account') "
            "ON CONFLICT (key) DO NOTHING"
        )
    )
    op.execute(
        sa.text(
            "INSERT INTO role_permissions (role_id, permission_id) "
            "SELECT r.id, p.id FROM roles r CROSS JOIN permissions p "
            "WHERE r.key = 'individual_customer' AND p.key = 'customer.self.read' "
            "ON CONFLICT (role_id, permission_id) DO NOTHING"
        )
    )


def downgrade():
    op.execute(
        sa.text(
            "DELETE FROM role_permissions WHERE permission_id IN "
            "(SELECT id FROM permissions WHERE key = 'customer.self.read') "
            "AND role_id IN (SELECT id FROM roles WHERE key = 'individual_customer')"
        )
    )
    op.execute(
        sa.text("DELETE FROM roles WHERE id = '09a78261-8830-4d5f-a019-000000000301'")
    )
    op.execute(
        sa.text("DELETE FROM permissions WHERE id = '09a78261-8830-4d5f-a019-000000000311'")
    )
    op.drop_index(
        "ix_customer_account_verification_tokens_customer_id",
        table_name="customer_account_verification_tokens",
    )
    op.drop_table("customer_account_verification_tokens")
    op.drop_constraint("uq_users_customer_id", "users", type_="unique")
    op.drop_column("users", "customer_id")
