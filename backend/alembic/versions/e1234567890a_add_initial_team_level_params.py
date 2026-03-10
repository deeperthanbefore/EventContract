"""Add initial team level params

Revision ID: e1234567890a
Revises: cdbd900f839a
Create Date: 2024-01-24 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'e1234567890a'
down_revision: Union[str, Sequence[str], None] = 'cdbd900f839a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 插入初始团队等级参数数据
    team_level_params_table = sa.table(
        'team_level_params',
        sa.column('level', sa.Integer),
        sa.column('requisite', sa.String),
        sa.column('reward_ratio', sa.Numeric)
    )
    
    # 插入团队等级参数数据（从低到高）
    op.bulk_insert(
        team_level_params_table,
        [
            {'level': 1, 'requisite': '1000,0', 'reward_ratio': 1.0},
            {'level': 2, 'requisite': '3000,30000', 'reward_ratio': 1.5},
            {'level': 3, 'requisite': '10000,100000', 'reward_ratio': 2.0},
            {'level': 4, 'requisite': '30000,300000', 'reward_ratio': 2.5},
            {'level': 5, 'requisite': '100000,1000000', 'reward_ratio': 3.0},
            {'level': 6, 'requisite': '300000,3000000', 'reward_ratio': 3.5},
            {'level': 7, 'requisite': '1000000,10000000', 'reward_ratio': 4.0},
            {'level': 8, 'requisite': '3000000,30000000', 'reward_ratio': 4.5},
            {'level': 9, 'requisite': '5000000,50000000', 'reward_ratio': 5.0},
        ]
    )


def downgrade() -> None:
    """Downgrade schema."""
    # 删除初始团队等级参数数据
    op.execute("DELETE FROM team_level_params WHERE level >= 1 AND level <= 5")
