"""merge_heads

Revision ID: aad7a7d24af9
Revises: c50536b39a30, e1234567890a
Create Date: 2025-11-25 10:56:03.927602

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'aad7a7d24af9'
down_revision: Union[str, Sequence[str], None] = ('c50536b39a30', 'e1234567890a')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
