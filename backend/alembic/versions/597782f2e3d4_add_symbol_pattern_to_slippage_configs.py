"""add_symbol_pattern_to_slippage_configs

Revision ID: 597782f2e3d4
Revises: e6de6f9ee850
Create Date: 2026-01-21 07:27:25.036261

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '597782f2e3d4'
down_revision: Union[str, Sequence[str], None] = 'e6de6f9ee850'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column(
        'slippage_configs',
        sa.Column(
            'symbol_pattern',
            sa.String(length=100),
            nullable=False,
            server_default="[\s\S]*",
            comment="市场符号的正则表达式（默认[\s\S]*匹配所有）"
        )
    )


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('slippage_configs', 'symbol_pattern')
