"""update_insurance_balance_tiers_add_currency_fields

Revision ID: 95001cb9db53
Revises: 35dac5fba0ec
Create Date: 2026-01-12 10:00:03.731287

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = '95001cb9db53'
down_revision: Union[str, Sequence[str], None] = '35dac5fba0ec'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


import json

def upgrade() -> None:
    """Update INSURANCE_BALANCE_TIERS to add currency fields."""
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
        
        # Add the new currency fields
        tiers_data['tiers_currency'] = 'USDT'  # Assuming USDT as the currency unit
        tiers_data['levels_currency'] = 'USDT'  # Assuming USDT as the currency unit
        
        # Update the record with the modified JSON
        conn.execute(
            sa.update(data_dictionary)
            .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
            .values(value=json.dumps(tiers_data))
        )
        print("Updated INSURANCE_BALANCE_TIERS with currency fields")
    else:
        print("INSURANCE_BALANCE_TIERS not found, skipping update")


def downgrade() -> None:
    """Remove currency fields from INSURANCE_BALANCE_TIERS."""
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
        
        # Remove the currency fields if they exist
        tiers_data.pop('tiers_currency', None)
        tiers_data.pop('levels_currency', None)
        
        # Update the record with the modified JSON
        conn.execute(
            sa.update(data_dictionary)
            .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
            .values(value=json.dumps(tiers_data))
        )
        print("Removed currency fields from INSURANCE_BALANCE_TIERS")
    else:
        print("INSURANCE_BALANCE_TIERS not found, skipping downgrade")
