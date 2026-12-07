"""Create market prices and candles tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0001_market_tables"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "market_prices",
        sa.Column("symbol", sa.String(length=24), primary_key=True),
        sa.Column("price", sa.Numeric(precision=30, scale=12), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_table(
        "market_candles",
        sa.Column("symbol", sa.String(length=24), primary_key=True),
        sa.Column("interval", sa.String(length=12), primary_key=True),
        sa.Column("timestamp", sa.DateTime(timezone=True), primary_key=True),
        sa.Column("open", sa.Numeric(precision=30, scale=12), nullable=False),
        sa.Column("high", sa.Numeric(precision=30, scale=12), nullable=False),
        sa.Column("low", sa.Numeric(precision=30, scale=12), nullable=False),
        sa.Column("close", sa.Numeric(precision=30, scale=12), nullable=False),
        sa.Column("volume", sa.Numeric(precision=30, scale=12), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("market_candles")
    op.drop_table("market_prices")
