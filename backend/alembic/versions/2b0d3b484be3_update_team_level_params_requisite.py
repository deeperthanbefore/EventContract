"""update team_level_params requisite values

Revision ID: 2b0d3b484be3
Revises: 06a7be24869e
Create Date: 2026-02-28 18:00:00.000000

"""
from typing import Sequence, Union

from alembic import op


# revision identifiers, used by Alembic.
revision: str = '2b0d3b484be3'
down_revision: Union[str, Sequence[str], None] = '06a7be24869e'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


# New requisite values keyed by level
NEW_VALUES = {
    1: '5000,0',
    2: '30000,300000',
    3: '100000,1000000',
    4: '300000,5000000',
    5: '1000000,30000000',
    6: '3000000,100000000',
    7: '10000000,500000000',
    8: '50000000,3000000000',
    9: '100000000,10000000000',
}

# Old requisite values for rollback
OLD_VALUES = {
    1: '1000,0',
    2: '3000,30000',
    3: '10000,100000',
    4: '30000,300000',
    5: '100000,1000000',
    6: '300000,3000000',
    7: '1000000,10000000',
    8: '3000000,30000000',
    9: '5000000,50000000',
}


def upgrade() -> None:
    for level, requisite in NEW_VALUES.items():
        op.execute(
            f"UPDATE team_level_params SET requisite = '{requisite}' WHERE level = {level}"
        )


def downgrade() -> None:
    for level, requisite in OLD_VALUES.items():
        op.execute(
            f"UPDATE team_level_params SET requisite = '{requisite}' WHERE level = {level}"
        )
