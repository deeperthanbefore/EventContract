"""Add user_balance_log table

Revision ID: f1234567890a
Revises: e9e3de49570f
Create Date: 2025-11-20 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'f1234567890a'
down_revision: Union[str, Sequence[str], None] = 'e9e3de49570f'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # Create user_balance_log table
    op.create_table(
        'user_balance_log',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False, comment='主键ID'),
        sa.Column('user_id', sa.Integer(), nullable=False, index=True, comment='用户id'),
        sa.Column('chain_id', sa.Integer(), nullable=False, default=0, comment='链 ID'),
        sa.Column('token_symbol', sa.String(length=100), nullable=False, default='', comment='代币符号'),
        sa.Column('trade_type', sa.Integer(), nullable=False, default=0, comment='交易类型: 0->收入; 1->支出'),
        sa.Column('trade_item', sa.Integer(), nullable=False, default=0, comment='交易项目'),
        sa.Column('value', sa.DECIMAL(precision=36, scale=18), nullable=False, default=0, comment='交易金额'),
        sa.Column('before_balance', sa.DECIMAL(precision=36, scale=18), nullable=False, default=0, comment='交易前余额'),
        sa.Column('after_balance', sa.DECIMAL(precision=36, scale=18), nullable=False, default=0, comment='交易后余额'),
        sa.Column('title', sa.String(length=100), nullable=False, default='', comment='交易标题'),
        sa.Column('note', sa.String(length=255), nullable=True, comment='备注'),
        sa.Column('source_id', sa.BIGINT(), nullable=True, comment='来源表id(可为空)'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='创建时间'),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False, comment='更新时间'),
        sa.PrimaryKeyConstraint('id'),
        comment='用户余额日志表'
    )


def downgrade() -> None:
    """Downgrade schema."""
    # Drop user_balance_log table
    op.drop_index(op.f('ix_user_balance_log_user_id'), table_name='user_balance_log')
    op.drop_table('user_balance_log')