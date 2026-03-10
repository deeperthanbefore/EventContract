"""add position and price snapshot models

Revision ID: a1b2c3d4e5f6
Revises: 5deddc378ae8
Create Date: 2025-11-19 08:50:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f6'
down_revision: Union[str, Sequence[str], None] = '5deddc378ae8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 创建 positions 表
    op.create_table(
        'positions',
        sa.Column('user_id', sa.Integer(), nullable=False, comment='用户 ID'),
        sa.Column('symbol', sa.String(length=20), nullable=False, comment='交易对符号（币安格式，如 BTCUSDT）'),
        sa.Column('direction', sa.String(length=10), nullable=False, comment='交易方向（LONG=看涨, SHORT=看跌）'),
        sa.Column('open_price', sa.DECIMAL(precision=20, scale=8), nullable=False, comment='开仓价格'),
        sa.Column('close_price', sa.DECIMAL(precision=20, scale=8), nullable=True, comment='平仓价格'),
        sa.Column('amount', sa.DECIMAL(precision=20, scale=8), nullable=False, comment='持仓金额'),
        sa.Column('token_symbol', sa.String(length=10), nullable=False, server_default='AXI', comment='持仓金额的代币符号'),
        sa.Column('timeframe', sa.String(length=5), nullable=False, comment='时间周期（1m, 15m, 1h, 4h, 1d, 1w）'),
        sa.Column('status', sa.String(length=20), nullable=False, server_default='ACTIVE', comment='持仓状态（ACTIVE, PENDING_SETTLEMENT, SETTLED）'),
        sa.Column('settlement_time', sa.DateTime(timezone=True), nullable=False, comment='预定结算时间（下一个 K 线周期开始时间）'),
        sa.Column('settled_at', sa.DateTime(timezone=True), nullable=True, comment='实际结算完成时间'),
        sa.Column('profit_loss', sa.DECIMAL(precision=20, scale=8), nullable=True, comment='盈亏金额'),
        sa.Column('settlement_trigger', sa.String(length=20), nullable=True, comment='结算触发方式（CELERY_TASK, SCAN_TASK）'),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False, comment='主键ID'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
        sa.CheckConstraint("direction IN ('LONG', 'SHORT')", name='ck_direction_valid'),
        sa.CheckConstraint("status IN ('ACTIVE', 'PENDING_SETTLEMENT', 'SETTLED')", name='ck_status_valid'),
        sa.CheckConstraint('amount > 0', name='ck_amount_positive'),
        sa.CheckConstraint('open_price > 0', name='ck_open_price_positive'),
        sa.CheckConstraint('close_price IS NULL OR close_price > 0', name='ck_close_price_positive'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_user_status', 'positions', ['user_id', 'status'])
    op.create_index('idx_settlement_time', 'positions', ['settlement_time'])
    op.create_index('idx_status_settlement', 'positions', ['status', 'settlement_time'])
    op.create_index(op.f('ix_positions_user_id'), 'positions', ['user_id'])

    # 创建 price_snapshots 表
    op.create_table(
        'price_snapshots',
        sa.Column('symbol', sa.String(length=20), nullable=False, comment='交易对符号（币安格式，如 BTCUSDT）'),
        sa.Column('price', sa.DECIMAL(precision=20, scale=8), nullable=False, comment='价格'),
        sa.Column('source', sa.String(length=50), nullable=False, comment='价格来源（BINANCE_TICKER, BINANCE_KLINE）'),
        sa.Column('timestamp', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='快照时间戳'),
        sa.Column('position_id', sa.Integer(), nullable=True, comment='关联的持仓 ID'),
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False, comment='主键ID'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
        sa.CheckConstraint('price > 0', name='ck_price_positive'),
        sa.CheckConstraint("source IN ('BINANCE_TICKER', 'BINANCE_KLINE')", name='ck_source_valid'),
        sa.ForeignKeyConstraint(['position_id'], ['positions.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('idx_symbol_timestamp', 'price_snapshots', ['symbol', 'timestamp'])
    op.create_index(op.f('ix_price_snapshots_symbol'), 'price_snapshots', ['symbol'])


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_index(op.f('ix_price_snapshots_symbol'), table_name='price_snapshots')
    op.drop_index('idx_symbol_timestamp', table_name='price_snapshots')
    op.drop_table('price_snapshots')
    
    op.drop_index(op.f('ix_positions_user_id'), table_name='positions')
    op.drop_index('idx_status_settlement', table_name='positions')
    op.drop_index('idx_settlement_time', table_name='positions')
    op.drop_index('idx_user_status', table_name='positions')
    op.drop_table('positions')
