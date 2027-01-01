from fastapi import FastAPI, HTTPException, Depends, Query
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, field_validator
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, Session
from sqlalchemy import create_engine, select, or_

# Constants
MIN_STRING_LENGTH = 1
MAX_STRING_LENGTH = 40
MAX_BOOK_PRICE = 1000000.0
MIN_BOOK_PRICE = 0.0
MIN_PUBLISH_YEAR = 1800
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

app = FastAPI()

# A helper function to return a dict version of a book
def book_to_dict(book_row: BookRow):
    return {
        'book_id': book_row.book_id,
        'title': book_row.title,
        'author': book_row.author,
        'year': book_row.year,
        'price': book_row.price,
        'isbn': book_row.isbn
    }

def get_session():
    with Session(engine) as session:
        # yield hands the session to the route and pauses the function
        # When the request is finished, it resumes- leaving the with block, closing the session
        yield session

# A helper function to raise a 404 if a book doesn't exist in bookstore.db, else return the book_id
# We will use Depends() on this helper
def require_book(book_id: int, session: Session = Depends(get_session)):
    book_row = session.get(BookRow, book_id)

    # If the book doesn't exist, cursor returns None
    if book_row is None:
        raise HTTPException(status_code=404, detail='Book Does Not Exist')
    return book_row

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
    # Build the query first
    query = select(BookRow)

    if author is not None:
        query = query.where(BookRow.author.ilike(f'%{author}%'))
    if max_price is not None:
        query = query.where(BookRow.price <= max_price)
    if min_year is not None:
        query = query.where(BookRow.year >= min_year)
    if q is not None:
        query = query.where(or_(BookRow.title.ilike(f'%{q}%'), BookRow.author.ilike(f'%{q}%')))

    query = query.order_by(BookRow.book_id).limit(limit).offset(skip)

    # Now SELECT with the correct query
    with Session(engine) as session:
        book_rows = session.scalars(query).all()

    return [book_to_dict(book_row) for book_row in book_rows]

# GET /books/{book_id}
@app.get('/books/{book_id}')
async def get_book(book_row: BookRow = Depends(require_book)):
    return book_to_dict(book_row)

# POST /books
# book: Book is an example of Request Body Parameter (declared using Pydantic model)
# It automatically- parses, checks for JSON object, validates and catches any exceptions
@app.post('/books', status_code=201)
async def post_book(book: Book, session: Session = Depends(get_session)):
    book_dict = book.model_dump()
    new_book = BookRow(
        title = book_dict['title'],
        author = book_dict['author'],
        year = book_dict['year'], 
        price = book_dict['price']
    )
    session.add(new_book)
    session.commit()

    return book_to_dict(new_book)

# PUT /books/{book_id}
@app.put('/books/{book_id}')
# Depends() first checks book_id validity and raises 404 if required
# book: Book raises 422 after that if json object is malformed
async def put_book(book: Book, book_row: BookRow = Depends(require_book), session: Session = Depends(get_session)):
    book_dict = book.model_dump()
    
    book_row.title = book_dict['title']
    book_row.author = book_dict['author']
    book_row.year = book_dict['year']
    book_row.price = book_dict['price']
    session.commit()

    return book_to_dict(book_row)

# DELETE /books/{book_id}
@app.delete('/books/{book_id}', status_code=204)
async def delete_book(book_row: BookRow = Depends(require_book), session: Session = Depends(get_session)):
    session.delete(book_row)
    session.commit()
