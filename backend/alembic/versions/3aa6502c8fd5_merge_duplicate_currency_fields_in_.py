"""merge_duplicate_currency_fields_in_insurance_balance_tiers

Revision ID: 3aa6502c8fd5
Revises: fcbb055f90ba
Create Date: 2026-01-13 09:46:39.406179

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '3aa6502c8fd5'
down_revision: Union[str, Sequence[str], None] = 'fcbb055f90ba'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


import json

def upgrade() -> None:
    """Merge duplicate currency fields in INSURANCE_BALANCE_TIERS."""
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
        
        # Merge duplicate currency fields into a single currency field
        # Use tiers_currency as the source (assuming both are the same)
        currency_value = tiers_data.get('tiers_currency', tiers_data.get('levels_currency', 'AXI'))
        tiers_data['currency'] = currency_value
        
        # Remove the duplicate currency fields
        tiers_data.pop('tiers_currency', None)
        tiers_data.pop('levels_currency', None)
        
        # Update the record with the modified JSON
        conn.execute(
            sa.update(data_dictionary)
            .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
            .values(value=json.dumps(tiers_data))
        )
        print("Merged duplicate currency fields in INSURANCE_BALANCE_TIERS")
    else:
        print("INSURANCE_BALANCE_TIERS not found, skipping merge")


def downgrade() -> None:
    """Split currency field back into duplicate currency fields in INSURANCE_BALANCE_TIERS."""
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
        
        # Split currency field back into duplicate currency fields
        currency_value = tiers_data.get('currency', 'AXI')
        tiers_data['tiers_currency'] = currency_value
        tiers_data['levels_currency'] = currency_value
        
        # Remove the single currency field
        tiers_data.pop('currency', None)
        
        # Update the record with the modified JSON
        conn.execute(
            sa.update(data_dictionary)
            .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
            .values(value=json.dumps(tiers_data))
        )
        print("Split currency field back into duplicate currency fields in INSURANCE_BALANCE_TIERS")
    else:
        print("INSURANCE_BALANCE_TIERS not found, skipping split")
