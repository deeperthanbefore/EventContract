"""add_gin_index_users_wallet_address

Revision ID: l1234567890a
Revises: j1234567890a
Create Date: 2026-02-27

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'l1234567890a'
down_revision: Union[str, Sequence[str], None] = 'k1234567890a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 启用 pg_trgm 扩展（已存在则跳过）
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    # 为 users.wallet_address 添加 GIN trigram 索引
    # 加速管理端 LIKE '%keyword%' 模糊搜索
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_users_wallet_address_trgm "
        "ON users USING gin (wallet_address gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_users_wallet_address_trgm")
