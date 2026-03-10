"""merge user_balance_log and position branches

Revision ID: 46b76d34a469
Revises: 602ad6feedda, f1234567890a
Create Date: 2025-11-21 06:24:49.178217

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '46b76d34a469'
down_revision: Union[str, Sequence[str], None] = ('602ad6feedda', 'f1234567890a')
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass
