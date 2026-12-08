"""bill merchant-paid home delivery in the monthly subscription invoice"""

import sqlalchemy as sa

from alembic import op

revision = "0013_merchant_home_bill"
down_revision = "0012_home_delivery_fee"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "subscription_invoices",
        sa.Column("subscription_fee_minor", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.add_column(
        "subscription_invoices",
        sa.Column("home_delivery_fees_minor", sa.BigInteger(), server_default="0", nullable=False),
    )
    op.execute(
        "UPDATE subscription_invoices "
        "SET subscription_fee_minor = amount_minor, home_delivery_fees_minor = 0"
    )
    op.create_table(
        "merchant_home_delivery_charges",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("merchant_id", sa.Uuid(), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("delivery_event_id", sa.Uuid(), nullable=False),
        sa.Column("invoice_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_merchant_home_delivery_charge_positive"),
        sa.CheckConstraint("currency = 'LYD'", name="ck_merchant_home_delivery_charge_currency"),
        sa.ForeignKeyConstraint(["created_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["delivery_event_id"], ["parcel_events.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["invoice_id"], ["subscription_invoices.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["merchant_id"], ["merchants.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("parcel_id", name="uq_merchant_home_delivery_charge_parcel"),
    )


def downgrade():
    op.drop_table("merchant_home_delivery_charges")
    op.drop_column("subscription_invoices", "home_delivery_fees_minor")
    op.drop_column("subscription_invoices", "subscription_fee_minor")
