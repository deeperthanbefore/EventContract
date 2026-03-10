"""Add indexes to position table for insurance query optimization

Revision ID: f3a5c1b2d4e6
Revises: 06f6def3b1d5
Create Date: 2026-01-14 16:30:00.000000

"""
from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = 'f3a5c1b2d4e6'
down_revision = '06f6def3b1d5'
branch_labels = None
depends_on = None


def upgrade():
    """
    Add indexes to position table to optimize insurance condition checks.
    The indexes are designed to speed up the query in check_insurance_conditions
    which filters by user_id, token_symbol, status, type and sorts by created_at.
    """
    # Add composite index for the main insurance query filters
    op.create_index(
        'idx_position_insurance_query',
        'positions',
        ['user_id', 'token_symbol', 'status', 'type', 'created_at'],
        unique=False
    )
    
    # Add individual indexes for frequently used filters
    op.create_index(
        'idx_position_user_id',
        'positions',
        ['user_id'],
        unique=False
    )
    
    op.create_index(
        'idx_position_token_symbol',
        'positions',
        ['token_symbol'],
        unique=False
    )
    
    op.create_index(
        'idx_position_status',
        'positions',
        ['status'],
        unique=False
    )
    
    op.create_index(
        'idx_position_type',
        'positions',
        ['type'],
        unique=False
    )
    
    op.create_index(
        'idx_position_created_at',
        'positions',
        ['created_at'],
        unique=False
    )


def downgrade():
    """
    Remove indexes added for insurance query optimization.
    """
    op.drop_index('idx_position_insurance_query', table_name='positions')
    op.drop_index('idx_position_user_id', table_name='positions')
    op.drop_index('idx_position_token_symbol', table_name='positions')
    op.drop_index('idx_position_status', table_name='positions')
    op.drop_index('idx_position_type', table_name='positions')
    op.drop_index('idx_position_created_at', table_name='positions')
