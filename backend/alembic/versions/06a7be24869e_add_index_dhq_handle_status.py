"""add_index_dhq_handle_status

Revision ID: 06a7be24869e
Revises: b7f9c2a1d4e8
Create Date: 2026-02-28 12:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '06a7be24869e'
down_revision: Union[str, Sequence[str], None] = 'b7f9c2a1d4e8'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_index('idx_dhq_handle_status', 'distribution_handle_queue', ['handle_status'])


def downgrade() -> None:
    op.drop_index('idx_dhq_handle_status', table_name='distribution_handle_queue')
