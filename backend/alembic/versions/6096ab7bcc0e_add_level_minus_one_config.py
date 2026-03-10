"""add_level_minus_one_config

Revision ID: 6096ab7bcc0e
Revises: cf260330c5de
Create Date: 2025-11-13 08:10:50.580557

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6096ab7bcc0e'
down_revision: Union[str, Sequence[str], None] = 'cf260330c5de'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. 删除旧的检查约束
    op.drop_constraint('ck_level_configs_level_positive', 'level_configs', type_='check')
    
    # 2. 添加新的检查约束（允许 -1）
    op.create_check_constraint(
        'ck_level_configs_level_valid',
        'level_configs',
        'level >= -1'
    )
    
    # 3. 插入 level = -1 的配置数据
    level_configs_table = sa.table(
        'level_configs',
        sa.column('level', sa.Integer),
        sa.column('commission_rate', sa.Numeric)
    )
    
    op.bulk_insert(
        level_configs_table,
        [
            {'level': -1, 'commission_rate': 0.0},  # 0% - 新用户不参与分成
        ]
    )


def downgrade() -> None:
    """Downgrade schema."""
    # 1. 删除 level = -1 的配置数据
    op.execute("DELETE FROM level_configs WHERE level = -1")
    
    # 2. 删除新的检查约束
    op.drop_constraint('ck_level_configs_level_valid', 'level_configs', type_='check')
    
    # 3. 恢复旧的检查约束
    op.create_check_constraint(
        'ck_level_configs_level_positive',
        'level_configs',
        'level >= 0'
    )
