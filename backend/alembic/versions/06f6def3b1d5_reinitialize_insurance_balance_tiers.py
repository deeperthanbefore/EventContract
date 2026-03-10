"""reinitialize_insurance_balance_tiers

Revision ID: 06f6def3b1d5
Revises: d58f37d9e353
Create Date: 2026-01-14 03:45:52.540556

"""
from typing import Sequence, Union
import json

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '06f6def3b1d5'
down_revision: Union[str, Sequence[str], None] = 'd58f37d9e353'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """重新初始化 INSURANCE_BALANCE_TIERS 配置"""
    data_dictionary = sa.table(
        'data_dictionary',
        sa.column('name', sa.String),
        sa.column('value', sa.Text),
    )
    
    # 新的 INSURANCE_BALANCE_TIERS 配置
    new_tiers_config = {
        "tiers": {
            1200: [1, 3, 8, 20, 50, 120, 300, 700],
            2400: [2, 6, 16, 40, 100, 240, 600, 1000],
            4800: [4, 12, 32, 80, 200, 480, 1200, 2800],
            9600: [8, 24, 64, 160, 400, 960, 2400, 5600],
            19200: [16, 48, 128, 320, 800, 1920, 4800, 11200],
            38400: [32, 96, 256, 640, 1600, 3840, 9600, 22400]
        },
        "currency": "AXI",
        "compensation_ratio": 0.8
    }
    
    # 更新配置
    op.get_bind().execute(
        sa.update(data_dictionary)
        .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
        .values(value=json.dumps(new_tiers_config))
    )
    print("重新初始化 INSURANCE_BALANCE_TIERS 配置成功")


def downgrade() -> None:
    """恢复到之前的配置，仅保留compensation_ratio字段"""
    data_dictionary = sa.table(
        'data_dictionary',
        sa.column('name', sa.String),
        sa.column('value', sa.Text),
    )
    
    # 回滚到基础配置，保留compensation_ratio
    rollback_config = {
        "tiers": {
            1200: [1, 3, 8, 20, 50, 120, 300, 700],
            2400: [2, 6, 16, 40, 100, 240, 600, 1000],
            4800: [4, 12, 32, 80, 200, 480, 1200, 2800],
            9600: [8, 24, 64, 160, 400, 960, 2400, 5600],
            19200: [16, 48, 128, 320, 800, 1920, 4800, 11200],
            38400: [32, 96, 256, 640, 1600, 3840, 9600, 22400]
        },
        "currency": "AXI",
        "compensation_ratio": 0.8
    }
    
    # 更新配置
    op.get_bind().execute(
        sa.update(data_dictionary)
        .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
        .values(value=json.dumps(rollback_config))
    )
    print("回滚 INSURANCE_BALANCE_TIERS 配置成功")
