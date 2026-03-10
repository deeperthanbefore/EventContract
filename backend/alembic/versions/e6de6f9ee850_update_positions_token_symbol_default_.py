"""update_positions_token_symbol_default_to_ama

Revision ID: e6de6f9ee850
Revises: 5359904c1e54
Create Date: 2026-01-19 07:34:55.573149

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'e6de6f9ee850'
down_revision: Union[str, Sequence[str], None] = '5359904c1e54'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.alter_column('positions', 'token_symbol',
               existing_type=sa.VARCHAR(length=10),
               server_default='AMA',
               existing_nullable=False)


def downgrade() -> None:
    """Downgrade schema."""
    op.alter_column('positions', 'token_symbol',
               existing_type=sa.VARCHAR(length=10),
               server_default='AXI',
               existing_nullable=False)
