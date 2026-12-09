"""store driver phone numbers for fleet operations"""

import sqlalchemy as sa

from alembic import op

revision = "0017_driver_phone_number"
down_revision = "0016_journal_reversals"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("drivers", sa.Column("phone_number", sa.String(40), nullable=True))


def downgrade():
    op.drop_column("drivers", "phone_number")
