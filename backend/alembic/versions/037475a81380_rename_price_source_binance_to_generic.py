"""rename price source binance to generic

Revision ID: 037475a81380
Revises: 9fe59f3791c3
Create Date: 2026-01-05 08:57:49.025910

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '037475a81380'
down_revision: Union[str, Sequence[str], None] = '9fe59f3791c3'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. 先删除旧的检查约束（否则 UPDATE 会触发约束验证失败）
    op.drop_constraint('ck_source_valid', 'price_snapshots', type_='check')
    
    # 2. 更新现有数据：BINANCE_TICKER -> SOURCE_TICKER, BINANCE_KLINE -> SOURCE_KLINE
    op.execute("UPDATE price_snapshots SET source = 'SOURCE_TICKER' WHERE source = 'BINANCE_TICKER'")
    op.execute("UPDATE price_snapshots SET source = 'SOURCE_KLINE' WHERE source = 'BINANCE_KLINE'")
    
    # 3. 添加新的检查约束
    op.create_check_constraint(
        'ck_source_valid',
        'price_snapshots',
        "source IN ('SOURCE_TICKER', 'SOURCE_KLINE', 'PRICE_ENGINE_MIXED', 'REDIS_CACHE', 'PRICE_ENGINE_BACKFILL', 'PRICE_ENGINE_TAIL_FILL')"
    )


def downgrade() -> None:
    """Downgrade schema."""
    # 1. 删除新的检查约束
    op.drop_constraint('ck_source_valid', 'price_snapshots', type_='check')
    
    # 2. 恢复旧的检查约束
    op.create_check_constraint(
        'ck_source_valid',
        'price_snapshots',
        "source IN ('BINANCE_TICKER', 'BINANCE_KLINE', 'PRICE_ENGINE_MIXED', 'REDIS_CACHE', 'PRICE_ENGINE_BACKFILL', 'PRICE_ENGINE_TAIL_FILL')"
    )
    
    # 3. 恢复数据：SOURCE_TICKER -> BINANCE_TICKER, SOURCE_KLINE -> BINANCE_KLINE
    op.execute("UPDATE price_snapshots SET source = 'BINANCE_TICKER' WHERE source = 'SOURCE_TICKER'")
    op.execute("UPDATE price_snapshots SET source = 'BINANCE_KLINE' WHERE source = 'SOURCE_KLINE'")
