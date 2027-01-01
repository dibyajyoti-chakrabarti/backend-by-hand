from fastapi import FastAPI, HTTPException, Depends, Query
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy import create_engine

# Constants
MIN_STRING_LENGTH = 1
MAX_STRING_LENGTH = 40
MAX_BOOK_PRICE = 1000000.0
MIN_BOOK_PRICE = 0.0
MIN_PUBLISH_YEAR = 1800
CONNECTION_STRING = 'host=localhost port=5432 dbname=postgres user=postgres password=bbh-dev'
DB_URL = 'postgresql+psycopg://postgres:bbh-dev@localhost:5432/postgres'

# A BookRow class for ORM
class Base(DeclarativeBase):
    pass

class BookRow(Base):
    __tablename__ = 'books'

    book_id: Mapped[int] = mapped_column(primary_key=True)
    title: Mapped[str] = mapped_column()
    author: Mapped[str] = mapped_column()
    year: Mapped[int] = mapped_column()
    price: Mapped[float] = mapped_column()
    isbn: Mapped[str | None] = mapped_column()

# Create an engine for the ORM
# echo=True helps us see server ORM logs
engine = create_engine(DB_URL, echo=True)

# A pool of PostgreSQL connections to be shared
pool = ConnectionPool(CONNECTION_STRING)

app = FastAPI()

# A helper function to help give a standardized response
def serialize_book(book_id):
    with Session(engine) as session:
        row = session.get(BookRow, book_id)

    if row is None:
        raise HTTPException(status_code=404, detail='Nothing Returned By Database')
    
    return {
        'book_id': row.book_id,
        'title': row.title,
        'author': row.author,
        'year': row.year,
        'price': row.price,
        'isbn': row.isbn
    }

# A helper function to raise a 404 if a book doesn't exist in bookstore.db, else return the book_id
# We will use Depends() on this helper
def require_book(book_id: int):
    with Session(engine) as session:
        row = session.get(BookRow, book_id)

    # If the book doesn't exist, cursor returns None
    if row is None:
        raise HTTPException(status_code=404, detail='Book Does Not Exist')
    return book_id

# A Pydantic BaseModel to validate a book
class Book(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid', str_strip_whitespace=True)
    
    title: str = Field(max_length=MAX_STRING_LENGTH, min_length=MIN_STRING_LENGTH)
    author: str = Field(max_length=MAX_STRING_LENGTH, min_length=MIN_STRING_LENGTH)
    year: int = Field(ge=MIN_PUBLISH_YEAR)
    price: float = Field(ge=MIN_BOOK_PRICE, le=MAX_BOOK_PRICE)

    # Everytime Pydantic evaluates the year, it has to run the checking function
    @field_validator('year')
    @classmethod
    def check_year(cls, value):
        if value > datetime.now().year:
            raise ValueError('Invalid Publish Year')
        return value

# GET /books
@app.get('/books')
async def list_books(
        author: str | None = None,
        max_price: float | None = None,
        min_year: int | None = None,
        q: str | None = None,
        # Use Query to make sure skip and limit are valid for our API
        skip: int = Query(default=0, ge=0), # Maps to OFFSET in SQL
        limit: int = Query(default=10, ge=0, le=100), # Maps to LIMIT in SQL
    ):
    # select_params is the tuple that will fill the ? placeholders in the select_query
    # where_params will help construct the where query dynamically
    select_params = []
    where_params = []

    # Each filter dynamically changes the select_query
    if author is not None:
        select_params.append(f'%{author}%')
        where_params.append('author ILIKE %s')
    if max_price is not None:
        select_params.append(max_price)
        where_params.append('price <= %s')
    if min_year is not None:
        select_params.append(min_year)
        where_params.append('year >= %s')
    if q is not None:
        select_params.extend([f'%{q}%', f'%{q}%'])
        # Parenthesize this clause because OR will loose its value otherwise
        where_params.append('( author ILIKE %s OR title ILIKE %s )')

    select_query = '''
        SELECT * FROM books
    '''
        
    # Attempt to filter only when there is a filter to work with
    if where_params:
        select_query += '\nWHERE '+' AND '.join(where_params)

    # Sort the table to ensure consitent delivery of data
    # Add the limit and skip filters for paging
    select_query += '''
        ORDER BY book_id
        LIMIT %s OFFSET %s
    '''
    select_params.extend([limit, skip])

    # At this point, we have the complete select_query
    with pool.connection() as conn:
        # Execute the select_query and supply select_params to it
        cur = conn.cursor(row_factory=dict_row)
        cur.execute(select_query, tuple(select_params))
        rows = cur.fetchall()

    response = [row for row in rows]
    return response

# GET /books/{book_id}
@app.get('/books/{book_id}')
async def get_book(book_id: int = Depends(require_book)):
    return serialize_book(book_id)

# POST /books
# book: Book is an example of Request Body Parameter (declared using Pydantic model)
# It automatically- parses, checks for JSON object, validates and catches any exceptions
@app.post('/books', status_code=201)
async def post_book(book: Book):
    with pool.connection() as conn:
        # RETURNING can help us get back the book_id which was just set by the DB for the new entry
        insert_query = '''
            INSERT INTO books (
                title, author, year, price
            )
            VALUES (
                %s, %s, %s, %s
            )
            RETURNING book_id
        '''
        book_dict = book.model_dump()
        inserted_row = conn.execute(insert_query, (book_dict['title'], book_dict['author'], book_dict['year'], book_dict['price'],)).fetchone()

    if inserted_row is None:
        raise HTTPException(status_code=500, detail='Nothing Returned By Database')
    return serialize_book(inserted_row[0])

# PUT /books/{book_id}
@app.put('/books/{book_id}')
# Depends() first checks book_id validity and raises 404 if required
# book: Book raises 422 after that if json object is malformed
async def put_book(book: Book, book_id: int = Depends(require_book)):
    with pool.connection() as conn:
        update_query = '''
            UPDATE books
            SET title = %s,
                author = %s,
                year = %s,
                price = %s
            WHERE book_id = %s
        '''
        book_dict = book.model_dump()
        conn.execute(update_query, (book_dict['title'], book_dict['author'], book_dict['year'], book_dict['price'], book_id,))

    return serialize_book(book_id)

# DELETE /books/{book_id}
@app.delete('/books/{book_id}', status_code=204)
async def delete_book(book_id: int = Depends(require_book)):
    with pool.connection() as conn:
        delete_query = '''
            DELETE FROM books
            WHERE book_id = %s
        '''
        conn.execute(delete_query, (book_id,))
