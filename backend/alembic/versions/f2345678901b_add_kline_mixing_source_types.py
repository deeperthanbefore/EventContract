"""add_kline_mixing_source_types

Revision ID: f2345678901b
Revises: efdab0cc32e9
Create Date: 2025-12-03

K线混合策略: 添加 PRICE_ENGINE_BACKFILL 和 PRICE_ENGINE_TAIL_FILL 来源类型
- PRICE_ENGINE_BACKFILL: 分钟开头回填（混合价格阶段开始时从 Redis 回填）
- PRICE_ENGINE_TAIL_FILL: 分钟结尾补足（混合价格阶段结束时继续存储）
"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f2345678901b'
down_revision: Union[str, Sequence[str], None] = 'efdab0cc32e9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 更新 check constraint 以支持 PRICE_ENGINE_BACKFILL 和 PRICE_ENGINE_TAIL_FILL 来源
    op.drop_constraint('ck_source_valid', 'price_snapshots', type_='check')
    op.create_check_constraint(
        'ck_source_valid',
        'price_snapshots',
        "source IN ('BINANCE_TICKER', 'BINANCE_KLINE', 'PRICE_ENGINE_MIXED', 'REDIS_CACHE', 'PRICE_ENGINE_BACKFILL', 'PRICE_ENGINE_TAIL_FILL')"
    )
    
    op.alter_column('price_snapshots', 'source',
               existing_type=sa.VARCHAR(length=50),
               comment='价格来源（BINANCE_TICKER, BINANCE_KLINE, PRICE_ENGINE_MIXED, REDIS_CACHE, PRICE_ENGINE_BACKFILL, PRICE_ENGINE_TAIL_FILL）',
               existing_comment='价格来源（BINANCE_TICKER, BINANCE_KLINE, PRICE_ENGINE_MIXED, REDIS_CACHE）',
               existing_nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    # 恢复原来的 check constraint（不包含 PRICE_ENGINE_BACKFILL 和 PRICE_ENGINE_TAIL_FILL）
    op.drop_constraint('ck_source_valid', 'price_snapshots', type_='check')
    op.create_check_constraint(
        'ck_source_valid',
        'price_snapshots',
        "source IN ('BINANCE_TICKER', 'BINANCE_KLINE', 'PRICE_ENGINE_MIXED', 'REDIS_CACHE')"
    )
    
    op.alter_column('price_snapshots', 'source',
               existing_type=sa.VARCHAR(length=50),
               comment='价格来源（BINANCE_TICKER, BINANCE_KLINE, PRICE_ENGINE_MIXED, REDIS_CACHE）',
               existing_comment='价格来源（BINANCE_TICKER, BINANCE_KLINE, PRICE_ENGINE_MIXED, REDIS_CACHE, PRICE_ENGINE_BACKFILL, PRICE_ENGINE_TAIL_FILL）',
               existing_nullable=False)
