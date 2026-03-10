"""update_insurance_balance_tiers_currency_to_axi

Revision ID: fcbb055f90ba
Revises: 95001cb9db53
Create Date: 2026-01-12 10:03:32.231162

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = 'fcbb055f90ba'
down_revision: Union[str, Sequence[str], None] = '95001cb9db53'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


import json

def upgrade() -> None:
    """Update INSURANCE_BALANCE_TIERS currency from USDT to AXI."""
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
        
        # Update the currency fields to AXI
        tiers_data['tiers_currency'] = 'AXI'
        tiers_data['levels_currency'] = 'AXI'
        
        # Update the record with the modified JSON
        conn.execute(
            sa.update(data_dictionary)
            .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
            .values(value=json.dumps(tiers_data))
        )
        print("Updated INSURANCE_BALANCE_TIERS currency to AXI")
    else:
        print("INSURANCE_BALANCE_TIERS not found, skipping update")


def downgrade() -> None:
    """Revert INSURANCE_BALANCE_TIERS currency from AXI to USDT."""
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
        
        # Update the currency fields back to USDT
        tiers_data['tiers_currency'] = 'USDT'
        tiers_data['levels_currency'] = 'USDT'
        
        # Update the record with the modified JSON
        conn.execute(
            sa.update(data_dictionary)
            .where(data_dictionary.c.name == 'INSURANCE_BALANCE_TIERS')
            .values(value=json.dumps(tiers_data))
        )
        print("Reverted INSURANCE_BALANCE_TIERS currency to USDT")
    else:
        print("INSURANCE_BALANCE_TIERS not found, skipping downgrade")
