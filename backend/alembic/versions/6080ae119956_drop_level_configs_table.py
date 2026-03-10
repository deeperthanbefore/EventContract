"""drop_level_configs_table

Revision ID: 6080ae119956
Revises: aad7a7d24af9
Create Date: 2025-11-25 11:22:55.879270

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '6080ae119956'
down_revision: Union[str, Sequence[str], None] = 'aad7a7d24af9'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.drop_index('ix_level_configs_level', table_name='level_configs')
    op.drop_table('level_configs')


def downgrade() -> None:
    """Downgrade schema."""
    op.create_table(
        'level_configs',
        sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
        sa.Column('level', sa.Integer(), nullable=False, comment='级别编号'),
        sa.Column('commission_rate', sa.Numeric(precision=5, scale=4), nullable=False, comment='佣金比例'),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.CheckConstraint('commission_rate >= 0 AND commission_rate <= 1', name='ck_level_configs_commission_rate_range'),
        sa.CheckConstraint('level >= -1', name='ck_level_configs_level_valid'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('level', name='uq_level_configs_level')
    )
    op.create_index('ix_level_configs_level', 'level_configs', ['level'], unique=True)
