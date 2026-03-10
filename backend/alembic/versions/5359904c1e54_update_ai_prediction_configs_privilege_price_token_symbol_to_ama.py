"""update_ai_prediction_configs_privilege_price_token_symbol_to_ama

Revision ID: 5359904c1e54
Revises: 66c8b4b807b5
Create Date: 2026-01-19 07:28:08.196017

"""
from typing import Sequence, Union
import json

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '5359904c1e54'
down_revision: Union[str, Sequence[str], None] = '66c8b4b807b5'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Update ai_prediction_configs privilege_price token_symbol from AXI to AMA."""
    # Get the ai_prediction_configs table
    ai_prediction_configs = sa.table(
        'ai_prediction_configs',
        sa.column('config_key', sa.String),
        sa.column('config_value', sa.JSON),
    )
    
    # Connect to database
    conn = op.get_bind()
    
    # Fetch the current privilege_price record
    result = conn.execute(
        sa.select(ai_prediction_configs.c.config_value).where(
            ai_prediction_configs.c.config_key == 'privilege_price'
        )
    )
    
    row = result.fetchone()
    if row:
        # Get the config_value (already a dict)
        price_data = row.config_value
        
        # Update the token_symbol field to AMA
        price_data['token_symbol'] = 'AMA'
        
        # Update the record with the modified dict
        conn.execute(
            sa.update(ai_prediction_configs)
            .where(ai_prediction_configs.c.config_key == 'privilege_price')
            .values(config_value=price_data)
        )
        print("Updated ai_prediction_configs privilege_price token_symbol to AMA")
    else:
        print("privilege_price not found in ai_prediction_configs, skipping update")


def downgrade() -> None:
    """Revert ai_prediction_configs privilege_price token_symbol from AMA to AXI."""
    # Get the ai_prediction_configs table
    ai_prediction_configs = sa.table(
        'ai_prediction_configs',
        sa.column('config_key', sa.String),
        sa.column('config_value', sa.JSON),
    )
    
    # Connect to database
    conn = op.get_bind()
    
    # Fetch the current privilege_price record
    result = conn.execute(
        sa.select(ai_prediction_configs.c.config_value).where(
            ai_prediction_configs.c.config_key == 'privilege_price'
        )
    )
    
    row = result.fetchone()
    if row:
        # Get the config_value (already a dict)
        price_data = row.config_value
        
        # Update the token_symbol field back to AXI
        price_data['token_symbol'] = 'AXI'
        
        # Update the record with the modified dict
        conn.execute(
            sa.update(ai_prediction_configs)
            .where(ai_prediction_configs.c.config_key == 'privilege_price')
            .values(config_value=price_data)
        )
        print("Reverted ai_prediction_configs privilege_price token_symbol to AXI")
    else:
        print("privilege_price not found in ai_prediction_configs, skipping downgrade")
