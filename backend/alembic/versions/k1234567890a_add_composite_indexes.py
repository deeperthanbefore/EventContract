"""add_composite_indexes

Revision ID: k1234567890a
Revises: j1234567890a
Create Date: 2026-02-27

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'k1234567890a'
down_revision: Union[str, Sequence[str], None] = 'j1234567890a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # user_balance_log: 按时间排序/筛选（管理端列表接口）
    op.create_index(
        'ix_user_balance_log_created_at',
        'user_balance_log',
        [sa.text('created_at DESC')],
    )
    # user_balance_log: 按用户+币种+交易项目聚合（/auth/me SUM 查询）
    op.create_index(
        'ix_user_balance_log_user_token_item',
        'user_balance_log',
        ['user_id', 'token_symbol', 'trade_item'],
    )
    # user_investment: 按用户+状态筛选（/my-stats、/investments 接口）
    op.create_index(
        'ix_user_investment_user_status',
        'user_investment',
        ['user_id', 'status'],
    )
    # user_power_wallet: 按用户+有效状态筛选（/referrals/overview 接口）
    op.create_index(
        'ix_user_power_wallet_user_effective',
        'user_power_wallet',
        ['user_id', 'effective_status'],
    )


def downgrade() -> None:
    op.drop_index('ix_user_power_wallet_user_effective', table_name='user_power_wallet')
    op.drop_index('ix_user_investment_user_status', table_name='user_investment')
    op.drop_index('ix_user_balance_log_user_token_item', table_name='user_balance_log')
    op.drop_index('ix_user_balance_log_created_at', table_name='user_balance_log')
