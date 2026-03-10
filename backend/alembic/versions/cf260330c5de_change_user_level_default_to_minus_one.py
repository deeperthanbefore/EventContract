"""change_user_level_default_to_minus_one

Revision ID: cf260330c5de
Revises: b64b9e62d048
Create Date: 2025-11-13 07:40:33.595340

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'cf260330c5de'
down_revision: Union[str, Sequence[str], None] = 'b64b9e62d048'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    # 1. 删除旧的检查约束
    op.drop_constraint('ck_users_user_level_positive', 'users', type_='check')
    
    # 2. 添加新的检查约束（允许 -1）
    op.create_check_constraint(
        'ck_users_user_level_valid',
        'users',
        'user_level >= -1'
    )
    
    # 3. 修改列的默认值为 -1
    op.alter_column('users', 'user_level',
                    existing_type=sa.Integer(),
                    server_default='-1',
                    existing_nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    # 1. 恢复列的默认值为 0
    op.alter_column('users', 'user_level',
                    existing_type=sa.Integer(),
                    server_default='0',
                    existing_nullable=False)
    
    # 2. 删除新的检查约束
    op.drop_constraint('ck_users_user_level_valid', 'users', type_='check')
    
    # 3. 恢复旧的检查约束
    op.create_check_constraint(
        'ck_users_user_level_positive',
        'users',
        'user_level >= 0'
    )
