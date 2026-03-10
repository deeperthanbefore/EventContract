"""update price source column comment

Revision ID: 206476d3b474
Revises: 037475a81380
Create Date: 2026-01-05 09:12:16.963395

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '206476d3b474'
down_revision: Union[str, Sequence[str], None] = '037475a81380'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.execute("""
        COMMENT ON COLUMN price_snapshots.source IS 
        '价格来源（SOURCE_TICKER, SOURCE_KLINE, PRICE_ENGINE_MIXED, REDIS_CACHE, PRICE_ENGINE_BACKFILL, PRICE_ENGINE_TAIL_FILL）'
    """)


def downgrade() -> None:
    """Downgrade schema."""
    op.execute("""
        COMMENT ON COLUMN price_snapshots.source IS 
        '价格来源（BINANCE_TICKER, BINANCE_KLINE, PRICE_ENGINE_MIXED, REDIS_CACHE, PRICE_ENGINE_BACKFILL, PRICE_ENGINE_TAIL_FILL）'
    """)
