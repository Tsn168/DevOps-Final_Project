"""Create the example records table."""

import sqlalchemy as sa
from alembic import op

revision = "0001_example_records"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "example_records",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("message", sa.String(length=255), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("example_records")
