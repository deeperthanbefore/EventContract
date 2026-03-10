"""add event_switch to user_insurance_wallet

Revision ID: 83cddfc1b844
Revises: 1b1be3694300
Create Date: 2026-01-29 06:14:17.572057

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '83cddfc1b844'
down_revision: Union[str, Sequence[str], None] = '1b1be3694300'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 添加 event_switch 字段
    op.add_column('user_insurance_wallet', sa.Column('event_switch', sa.Integer(), nullable=True, server_default='0', comment='事件合约保险开关: 0->关闭; 1->开启'))
    
    # 更新 switch 字段的注释
    op.alter_column('user_insurance_wallet', 'switch',
               existing_type=sa.INTEGER(),
               comment='AI预测保险开关: 0->关闭; 1->开启',
               existing_comment='保险开关: 0->关闭; 1->开启')


def downgrade() -> None:
    """Downgrade schema."""
    # 恢复 switch 字段的注释
    op.alter_column('user_insurance_wallet', 'switch',
               existing_type=sa.INTEGER(),
               comment='保险开关: 0->关闭; 1->开启',
               existing_comment='AI预测保险开关: 0->关闭; 1->开启')
    
    # 删除 event_switch 字段
    op.drop_column('user_insurance_wallet', 'event_switch')
