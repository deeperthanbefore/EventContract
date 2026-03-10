"""seed_insurance_balance_tiers

Revision ID: a1b2c3d4e5f7
Revises: 206476d3b474
Create Date: 2026-01-10

"""
from typing import Sequence, Union
import json

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'a1b2c3d4e5f7'
down_revision: Union[str, Sequence[str], None] = '206476d3b474'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """修改 value 字段类型并插入 INSURANCE_BALANCE_TIERS 配置"""
    # 先修改 value 字段类型为 TEXT
    op.alter_column(
        'data_dictionary',
        'value',
        type_=sa.Text(),
        existing_type=sa.String(50),
        existing_nullable=False
    )
    
    data_dictionary = sa.table(
        'data_dictionary',
        sa.column('name', sa.String),
        sa.column('value', sa.Text),
        sa.column('comment', sa.String),
        sa.column('show_status', sa.Integer),
    )
    
    tiers_data = {
        "tiers": [1200, 2400, 4800, 9600, 19200, 38400],
        "levels": [
            [1, 2, 4, 8, 16, 32],
            [3, 6, 12, 24, 48, 96],
            [8, 16, 32, 64, 128, 256],
            [20, 40, 80, 160, 320, 640],
            [50, 100, 200, 400, 800, 1600],
            [120, 240, 480, 960, 1920, 3840],
            [300, 600, 1200, 2400, 4800, 9600],
            [700, 1000, 2800, 5600, 11200, 22400]
        ]
    }
    
    # 检查是否已存在
    result = op.get_bind().execute(
        sa.select(data_dictionary.c.name).where(
            data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS'
        )
    )
    
    if result.fetchone() is None:
        op.get_bind().execute(
            sa.insert(data_dictionary).values(
                name='INSURANCE_BALANCE_TIERS',
                value=json.dumps(tiers_data),
                comment='保险仓位体系',
                show_status=0
            )
        )
        print("插入 INSURANCE_BALANCE_TIERS 配置成功")
    else:
        print("INSURANCE_BALANCE_TIERS 已存在，跳过")


def downgrade() -> None:
    """删除 INSURANCE_BALANCE_TIERS 配置并恢复字段类型"""
    data_dictionary = sa.table(
        'data_dictionary',
        sa.column('name', sa.String),
    )
    
    op.get_bind().execute(
        sa.delete(data_dictionary).where(
            data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS'
        )
    )
    
    # 恢复 value 字段类型
    op.alter_column(
        'data_dictionary',
        'value',
        type_=sa.String(50),
        existing_type=sa.Text(),
        existing_nullable=False
    )
