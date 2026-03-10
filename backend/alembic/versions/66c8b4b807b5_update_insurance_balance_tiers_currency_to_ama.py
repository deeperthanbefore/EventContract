"""update_insurance_balance_tiers_currency_to_ama

Revision ID: 66c8b4b807b5
Revises: f3a5c1b2d4e6
Create Date: 2026-01-19 07:22:05.631482

"""
from typing import Sequence, Union
import json

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '66c8b4b807b5'
down_revision: Union[str, Sequence[str], None] = 'f3a5c1b2d4e6'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Update INSURANCE_BALANCE_TIERS currency from AXI to AMA."""
    # Get the data_dictionary table
    data_dictionary = sa.table(
        'data_dictionary',
        sa.column('name', sa.String),
        sa.column('value', sa.Text),
    )
    
    # Connect to database
    conn = op.get_bind()
    
    # Fetch the current INSURANCE_BALANCE_TIERS record
    result = conn.execute(
        sa.select(data_dictionary.c.value).where(
            data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS'
        )
    )
    
    row = result.fetchone()
    if row:
        # Parse the current JSON value
        tiers_data = json.loads(row.value)
        
        # Update the currency field to AMA
        tiers_data['currency'] = 'AMA'
        
        # Update the record with the modified JSON
        conn.execute(
            sa.update(data_dictionary)
            .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
            .values(value=json.dumps(tiers_data))
        )
        print("Updated INSURANCE_BALANCE_TIERS currency to AMA")
    else:
        print("INSURANCE_BALANCE_TIERS not found, skipping update")


def downgrade() -> None:
    """Revert INSURANCE_BALANCE_TIERS currency from AMA to AXI."""
    # Get the data_dictionary table
    data_dictionary = sa.table(
        'data_dictionary',
        sa.column('name', sa.String),
        sa.column('value', sa.Text),
    )
    
    # Connect to database
    conn = op.get_bind()
    
    # Fetch the current INSURANCE_BALANCE_TIERS record
    result = conn.execute(
        sa.select(data_dictionary.c.value).where(
            data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS'
        )
    )
    
    row = result.fetchone()
    if row:
        # Parse the current JSON value
        tiers_data = json.loads(row.value)
        
        # Update the currency field back to AXI
        tiers_data['currency'] = 'AXI'
        
        # Update the record with the modified JSON
        conn.execute(
            sa.update(data_dictionary)
            .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
            .values(value=json.dumps(tiers_data))
        )
        print("Reverted INSURANCE_BALANCE_TIERS currency to AXI")
    else:
        print("INSURANCE_BALANCE_TIERS not found, skipping downgrade")
