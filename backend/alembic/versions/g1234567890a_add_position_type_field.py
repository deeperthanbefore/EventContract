"""add position type field

Revision ID: g1234567890a
Revises: f2345678901b
Create Date: 2025-12-05 10:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'g1234567890a'
down_revision: Union[str, Sequence[str], None] = 'f2345678901b'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema.
    
    添加 position type 字段，用于区分普通仓位(0)和AI预测仓位(1)。
    Requirements: 1.3
    """
    # 1. 添加 type 列，默认值为 0
    op.add_column(
        'positions',
        sa.Column(
            'type',
            sa.Integer(),
            nullable=False,
            server_default='0',
            comment='仓位类型（0=普通仓位, 1=AI预测仓位）'
        )
    )
    
    # 2. 更新现有记录的 type 值为 0（由于 server_default 已设置，新增列时会自动填充）
    # 显式更新以确保所有现有记录都有正确的值
    op.execute("UPDATE positions SET type = 0 WHERE type IS NULL")
    
    # 3. 删除旧索引 idx_user_status
    op.drop_index('idx_user_status', table_name='positions')
    
    # 4. 创建新索引 idx_user_status_type（包含 type 字段）
    op.create_index(
        'idx_user_status_type',
        'positions',
        ['user_id', 'status', 'type']
    )


def downgrade() -> None:
    """Downgrade schema."""
    # 1. 删除新索引
    op.drop_index('idx_user_status_type', table_name='positions')
    
    # 2. 恢复旧索引
    op.create_index('idx_user_status', 'positions', ['user_id', 'status'])
    
    # 3. 删除 type 列
    op.drop_column('positions', 'type')
