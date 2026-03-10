"""add_two_phase_settlement_fields_to_position

Revision ID: 12aa63007877
Revises: b07e2d915969
Create Date: 2026-02-12 09:10:43.130470

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision: str = '12aa63007877'
down_revision: Union[str, Sequence[str], None] = 'b07e2d915969'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column('positions', sa.Column('first_close_price', sa.DECIMAL(precision=20, scale=8), nullable=True, comment='第一次快速结算价格（Redis实时价格）'))
    op.add_column('positions', sa.Column('first_settled_at', sa.DateTime(timezone=True), nullable=True, comment='第一次结算时间'))
    op.add_column('positions', sa.Column('final_close_price', sa.DECIMAL(precision=20, scale=8), nullable=True, comment='最终结算价格（K线close价）'))


def downgrade() -> None:
    op.drop_column('positions', 'final_close_price')
    op.drop_column('positions', 'first_settled_at')
    op.drop_column('positions', 'first_close_price')
