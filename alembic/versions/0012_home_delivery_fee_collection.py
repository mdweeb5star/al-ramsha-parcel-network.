"""record recipient-paid home delivery charges"""

import sqlalchemy as sa

from alembic import op

revision = "0012_home_delivery_fee"
down_revision = "0011_subscription_billing"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("parcels", sa.Column("home_delivery_payer", sa.String(length=16)))
    op.create_check_constraint(
        "ck_parcel_home_delivery_payer",
        "parcels",
        "home_delivery_payer IS NULL OR home_delivery_payer IN ('merchant', 'recipient')",
    )
    op.create_table(
        "home_delivery_payments",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("parcel_id", sa.Uuid(), nullable=False),
        sa.Column("payer_type", sa.String(length=16), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("payment_method", sa.String(length=40), nullable=False),
        sa.Column("idempotency_key", sa.String(length=120), nullable=False),
        sa.Column("delivery_event_id", sa.Uuid(), nullable=False),
        sa.Column("collected_by", sa.Uuid(), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("journal_id", sa.Uuid(), nullable=False),
        sa.CheckConstraint("amount_minor > 0", name="ck_home_delivery_payment_positive"),
        sa.CheckConstraint("currency = 'LYD'", name="ck_home_delivery_payment_currency"),
        sa.CheckConstraint("payer_type = 'recipient'", name="ck_home_delivery_payment_payer"),
        sa.ForeignKeyConstraint(["collected_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["delivery_event_id"], ["parcel_events.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["journal_id"], ["financial_journals.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["parcel_id"], ["parcels.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("delivery_event_id", name="uq_home_delivery_payment_event"),
        sa.UniqueConstraint("idempotency_key", name="uq_home_delivery_payment_idempotency_key"),
        sa.UniqueConstraint("parcel_id", name="uq_home_delivery_payment_parcel"),
    )


def downgrade():
    op.drop_table("home_delivery_payments")
    op.drop_constraint("ck_parcel_home_delivery_payer", "parcels", type_="check")
    op.drop_column("parcels", "home_delivery_payer")
