"""add_gin_index_team_path_all_parent_id

Revision ID: j1234567890a
Revises: i1234567890a
Create Date: 2026-02-27

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = 'j1234567890a'
down_revision: Union[str, Sequence[str], None] = 'i1234567890a'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 启用 pg_trgm 扩展（已存在则跳过）
    op.execute("CREATE EXTENSION IF NOT EXISTS pg_trgm")
    # 为 team_paths.all_parent_id 添加 GIN trigram 索引，加速 LIKE '%/id/%' 查询
    op.execute(
        "CREATE INDEX IF NOT EXISTS ix_team_paths_all_parent_id_trgm "
        "ON team_paths USING gin (all_parent_id gin_trgm_ops)"
    )


def downgrade() -> None:
    op.execute("DROP INDEX IF EXISTS ix_team_paths_all_parent_id_trgm")
