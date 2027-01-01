"""make book columns not null

Revision ID: 2fb26a86c250
Revises: 44725efa2707
Create Date: 2027-01-01 22:05:03.661227

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '2fb26a86c250'
down_revision: Union[str, Sequence[str], None] = '44725efa2707'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    make_cols_not_null_query = '''
    ALTER TABLE books
        ALTER COLUMN title SET NOT NULL,
        ALTER COLUMN author SET NOT NULL,
        ALTER COLUMN year SET NOT NULL,
        ALTER COLUMN price SET NOT NULL
    '''
    op.execute(make_cols_not_null_query)


def downgrade() -> None:
    """Downgrade schema."""
    make_cols_null_query = '''
    ALTER TABLE books
        ALTER COLUMN title DROP NOT NULL,
        ALTER COLUMN author DROP NOT NULL,
        ALTER COLUMN year DROP NOT NULL,
        ALTER COLUMN price DROP NOT NULL
    '''
    op.execute(make_cols_null_query)
