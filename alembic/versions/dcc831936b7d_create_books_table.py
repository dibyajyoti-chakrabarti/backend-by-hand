"""create books table

Revision ID: dcc831936b7d
Revises: 
Create Date: 2027-01-01 20:16:03.459502

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'dcc831936b7d'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    create_query = '''
    CREATE TABLE IF NOT EXISTS books(
        book_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
        title TEXT,
        author TEXT,
        year INTEGER,
        price DOUBLE PRECISION
    )
    '''
    op.execute(create_query)


def downgrade() -> None:
    """Downgrade schema."""
    drop_query = '''
    DROP TABLE books;
    '''
    op.execute(drop_query)
