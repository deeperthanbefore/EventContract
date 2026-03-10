"""add_external_users_table

Revision ID: h1234567890a
Revises: 06f6def3b1d5, 12aa63007877, g1234567890a
Create Date: 2026-02-26

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'h1234567890a'
down_revision: Union[str, Sequence[str], None] = ('06f6def3b1d5', '12aa63007877', 'g1234567890a')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        'external_users',
        sa.Column('uid', sa.BigInteger, primary_key=True, autoincrement=False, comment='外部系统用户 ID（雪花 ID）'),
        sa.Column('parent_uid', sa.BigInteger, nullable=True, comment='上级用户的外部 UID'),
        sa.Column('wallet_address', sa.String(42), nullable=True, unique=True, comment='钱包地址'),
        sa.Column('user_level', sa.Integer, nullable=False, server_default='0', comment='用户等级'),
        sa.Column('user_level_type', sa.Integer, nullable=False, server_default='0', comment='用户等级类型（0->自动; 1->手动）'),
        sa.Column('referrer_code', sa.String(10), nullable=True, comment='邀请码'),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        sa.Column('updated_at', sa.DateTime(timezone=True), nullable=False, server_default=sa.text('now()')),
        comment='外部用户表',
    )
    op.create_index('ix_external_users_parent_uid', 'external_users', ['parent_uid'])


def downgrade() -> None:
    op.drop_index('ix_external_users_parent_uid', table_name='external_users')
    op.drop_table('external_users')
