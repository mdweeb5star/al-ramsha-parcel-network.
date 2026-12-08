"""maker-checker expense and driver payment vouchers"""

import sqlalchemy as sa

from alembic import op

revision = "0014_finance_vouchers"
down_revision = "0013_merchant_home_bill"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "financial_vouchers",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("code", sa.String(length=40), nullable=False),
        sa.Column("kind", sa.String(length=24), nullable=False),
        sa.Column("amount_minor", sa.BigInteger(), nullable=False),
        sa.Column("currency", sa.String(length=3), nullable=False),
        sa.Column("description", sa.String(length=500), nullable=False),
        sa.Column("debit_account_id", sa.Uuid(), nullable=False),
        sa.Column("credit_account_id", sa.Uuid(), nullable=False),
        sa.Column("driver_id", sa.Uuid(), nullable=True),
        sa.Column("payment_reference", sa.String(length=120), nullable=True),
        sa.Column("status", sa.String(length=20), nullable=False),
        sa.Column("proposed_by", sa.Uuid(), nullable=False),
        sa.Column("approved_by", sa.Uuid(), nullable=True),
        sa.Column("paid_by", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("paid_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("journal_id", sa.Uuid(), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.CheckConstraint("amount_minor > 0", name="ck_financial_voucher_positive_amount"),
        sa.CheckConstraint(
            "kind IN ('operating_expense', 'driver_payment')", name="ck_financial_voucher_kind"
        ),
        sa.CheckConstraint(
            "status IN ('draft', 'approved', 'paid')", name="ck_financial_voucher_status"
        ),
        sa.CheckConstraint(
            "(kind = 'driver_payment' AND driver_id IS NOT NULL) OR "
            "(kind = 'operating_expense' AND driver_id IS NULL)",
            name="ck_financial_voucher_driver_kind",
        ),
        sa.ForeignKeyConstraint(["approved_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(
            ["credit_account_id"], ["financial_accounts.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(
            ["debit_account_id"], ["financial_accounts.id"], ondelete="RESTRICT"
        ),
        sa.ForeignKeyConstraint(["driver_id"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["journal_id"], ["financial_journals.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["paid_by"], ["users.id"], ondelete="RESTRICT"),
        sa.ForeignKeyConstraint(["proposed_by"], ["users.id"], ondelete="RESTRICT"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("code", name="uq_financial_voucher_code"),
        sa.UniqueConstraint("journal_id", name="uq_financial_voucher_journal"),
    )


def downgrade():
    op.drop_table("financial_vouchers")
