"""add isbn to books

Revision ID: 44725efa2707
Revises: dcc831936b7d
Create Date: 2027-01-01 20:38:00.320032

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '44725efa2707'
down_revision: Union[str, Sequence[str], None] = 'dcc831936b7d'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    add_isbn_column_query = '''
    ALTER TABLE books
    ADD COLUMN isbn TEXT
    '''
    op.execute(add_isbn_column_query)


def downgrade() -> None:
    """Downgrade schema."""
    drop_isbn_column_query = '''
    ALTER TABLE books
    DROP COLUMN isbn
    '''
    op.execute(drop_isbn_column_query)
