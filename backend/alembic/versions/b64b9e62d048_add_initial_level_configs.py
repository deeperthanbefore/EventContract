"""Add initial level configs

Revision ID: b64b9e62d048
Revises: 30a213ccce66
Create Date: 2025-11-13 02:34:15.669682

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'b64b9e62d048'
down_revision: Union[str, Sequence[str], None] = '30a213ccce66'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 插入初始级别配置数据
    level_configs_table = sa.table(
        'level_configs',
        sa.column('level', sa.Integer),
        sa.column('commission_rate', sa.Numeric)
    )
    
    # 插入 9 个级别配置（level 0-8，commission_rate 1%-5%）
    op.bulk_insert(
        level_configs_table,
        [
            {'level': 0, 'commission_rate': 0.01},  # 1%
            {'level': 1, 'commission_rate': 0.015}, # 1.5%
            {'level': 2, 'commission_rate': 0.02},  # 2%
            {'level': 3, 'commission_rate': 0.025}, # 2.5%
            {'level': 4, 'commission_rate': 0.03},  # 3%
            {'level': 5, 'commission_rate': 0.035}, # 3.5%
            {'level': 6, 'commission_rate': 0.04},  # 4%
            {'level': 7, 'commission_rate': 0.045}, # 4.5%
            {'level': 8, 'commission_rate': 0.05},  # 5%
        ]
    )


def downgrade() -> None:
    """Downgrade schema."""
    # 删除初始级别配置数据
    op.execute("DELETE FROM level_configs WHERE level >= 0 AND level <= 8")
