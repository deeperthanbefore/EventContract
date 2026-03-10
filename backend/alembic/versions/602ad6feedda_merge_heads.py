"""merge heads

Revision ID: 602ad6feedda
Revises: a1b2c3d4e5f6, cdbd900f839a
Create Date: 2025-11-20 08:47:52.814621

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '602ad6feedda'
down_revision: Union[str, Sequence[str], None] = ('a1b2c3d4e5f6', 'cdbd900f839a')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
