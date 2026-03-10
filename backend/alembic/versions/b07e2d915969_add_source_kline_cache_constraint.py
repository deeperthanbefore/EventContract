"""add_source_kline_cache_constraint

Revision ID: b07e2d915969
Revises: 83cddfc1b844
Create Date: 2026-02-04 06:27:55.578383

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'b07e2d915969'
down_revision: Union[str, Sequence[str], None] = '83cddfc1b844'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """更新 price_snapshots 表的 CHECK 约束，添加 SOURCE_KLINE_CACHE 支持."""
    # 删除旧约束
    op.drop_constraint('ck_source_valid', 'price_snapshots', type_='check')
    # 创建新约束（包含 SOURCE_KLINE_CACHE）
    op.create_check_constraint(
        'ck_source_valid',
        'price_snapshots',
        "source IN ('SOURCE_TICKER', 'SOURCE_KLINE', 'SOURCE_KLINE_CACHE', 'PRICE_ENGINE_MIXED', 'REDIS_CACHE', 'PRICE_ENGINE_BACKFILL', 'PRICE_ENGINE_TAIL_FILL')"
    )


def downgrade() -> None:
    """恢复 price_snapshots 表的 CHECK 约束，移除 SOURCE_KLINE_CACHE."""
    # 删除新约束
    op.drop_constraint('ck_source_valid', 'price_snapshots', type_='check')
    # 恢复旧约束（不包含 SOURCE_KLINE_CACHE）
    op.create_check_constraint(
        'ck_source_valid',
        'price_snapshots',
        "source IN ('SOURCE_TICKER', 'SOURCE_KLINE', 'PRICE_ENGINE_MIXED', 'REDIS_CACHE', 'PRICE_ENGINE_BACKFILL', 'PRICE_ENGINE_TAIL_FILL')"
    )
