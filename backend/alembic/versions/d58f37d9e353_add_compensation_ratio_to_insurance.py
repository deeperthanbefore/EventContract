"""add_compensation_ratio_to_insurance

Revision ID: d58f37d9e353
Revises: 3aa6502c8fd5
Create Date: 2026-01-14 03:36:33.491375

"""
from typing import Sequence, Union
import json

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'd58f37d9e353'
down_revision: Union[str, Sequence[str], None] = '3aa6502c8fd5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """更新 INSURANCE_BALANCE_TIERS 配置，添加 compensation_ratio 字段"""
    data_dictionary = sa.table(
        'data_dictionary',
        sa.column('name', sa.String),
        sa.column('value', sa.Text),
    )
    
    # 查询当前的 INSURANCE_BALANCE_TIERS 配置
    result = op.get_bind().execute(
        sa.select(data_dictionary.c.value).where(
            data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS'
        )
    )
    
    current_value = result.scalar_one_or_none()
    if current_value:
        tiers_data = json.loads(current_value)
        
        # 添加 compensation_ratio 字段，值为 0.8
        tiers_data['compensation_ratio'] = 0.8
        
        # 更新配置
        op.get_bind().execute(
            sa.update(data_dictionary)
            .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
            .values(value=json.dumps(tiers_data))
        )
        print("更新 INSURANCE_BALANCE_TIERS 配置，添加 compensation_ratio 成功")
    else:
        print("INSURANCE_BALANCE_TIERS 配置不存在，跳过更新")


def downgrade() -> None:
    """移除 INSURANCE_BALANCE_TIERS 配置中的 compensation_ratio 字段"""
    data_dictionary = sa.table(
        'data_dictionary',
        sa.column('name', sa.String),
        sa.column('value', sa.Text),
    )
    
    # 查询当前的 INSURANCE_BALANCE_TIERS 配置
    result = op.get_bind().execute(
        sa.select(data_dictionary.c.value).where(
            data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS'
        )
    )
    
    current_value = result.scalar_one_or_none()
    if current_value:
        tiers_data = json.loads(current_value)
        
        # 移除 compensation_ratio 字段
        if 'compensation_ratio' in tiers_data:
            del tiers_data['compensation_ratio']
            
            # 更新配置
            op.get_bind().execute(
                sa.update(data_dictionary)
                .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
                .values(value=json.dumps(tiers_data))
            )
            print("移除 INSURANCE_BALANCE_TIERS 配置中的 compensation_ratio 成功")
    else:
        print("INSURANCE_BALANCE_TIERS 配置不存在，跳过回滚")
