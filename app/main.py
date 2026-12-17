from fastapi import FastAPI, HTTPException, Request
from datetime import datetime
from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator

# Constants
BOOKS = {
    1: {
        'title': 'The Midnight Library',
        'author': 'Matt Haig',
        'year': 2020,
        'price': 14.99,
    },
    2: {
        'title': 'Project Hail Mary',
        'author': 'Andy Weir',
        'year': 2021,
        'price': 18.50,
    },
    3: {
        'title': 'Atomic Habits',
        'author': 'James Clear',
        'year': 2018,
        'price': 16.00,
    },
}
MIN_STRING_LENGTH = 1
MAX_STRING_LENGTH = 40
MAX_BOOK_PRICE = 1000000.0
MIN_BOOK_PRICE = 0.0
MIN_PUBLISH_YEAR = 1800

app = FastAPI()
curr_id = len(BOOKS)+1

# A helper function to help give a standardized response
def serialize_book(book_id):
    book = BOOKS[book_id].copy()
    book['book_id'] = book_id
    return book

# A Pydantic BaseModel to validate books instead of a helper function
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

# Helper function to format e.errors() where e is a ValidationError
def format_validation_error(validation_error):
    detail = []
    # Here, validation_error.errors() is a list of dicts where each dict is an issue/ error
    for entry in validation_error.errors():
        issue = {}
        issue['field'] = entry['loc'][0]
        issue['message'] = entry['msg']
        detail.append(issue)
    return detail

@app.get('/books')
async def list_books(
        author: str | None = None,
        max_price: float | None = None,
        min_year: int | None = None,
        q: str | None = None,
        skip: int = 0,
        limit: int = 10, # For Pagination
    ):
    response = [serialize_book(book_id) for book_id in BOOKS]

    if author is not None:
        response = [entry for entry in response if author.lower() in entry['author'].lower()]
    if max_price is not None:
        response = [entry for entry in response if entry['price'] <= max_price]
    if min_year is not None:
        response = [entry for entry in response if entry['year'] >= min_year]
    if q is not None:
        response = [entry for entry in response if q.lower() in entry['title'].lower() or q.lower() in entry['author'].lower()]
    return response[skip: skip+limit]

@app.get('/books/{book_id}')
async def get_book(book_id: int):
    if book_id not in BOOKS:
        raise HTTPException(status_code=404, detail='Book Does Not Exist')
    return serialize_book(book_id)

@app.post('/books', status_code=201)
async def post_book(request: Request):
    global curr_id

    # Try to filter out malformed json bodies
    # Don't send a 400 because the request by itself is fine
    # Malformed JSON body returns 400 Bad Request
    try:
        body = await request.json()
    # ValueError might be broad but it covers both json.JSONDecodeError and UnicodeDecodeError
    # ValueError is the parent class to both
    except ValueError:
        raise HTTPException(status_code=400, detail='Not valid JSON')

    # Anything other than dict is not fine
    # Do this before validating the Book BaseModel
    if not isinstance(body, dict):
        # A JSON object is strictly an unordered collection of "key": value pairs enclosed in {}
        raise HTTPException(status_code=422, detail=[{'field': None, 'message': 'Not Valid JSON Object'}])
    
    # Insert the book into the static dictionary if the book is valid
    # model_validate returns the Book instance so use model_dump() to extract the dict
    try:
        BOOKS[curr_id] = Book.model_validate(body).model_dump()
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=format_validation_error(e))
    curr_id+=1
    
    return serialize_book(curr_id-1)

@app.put('/books/{book_id}')
async def put_book(book_id: int, request: Request):
    if book_id not in BOOKS:
        raise HTTPException(status_code=404, detail='Book Does Not Exist')
    try:
        body = await request.json()
    except ValueError:
        raise HTTPException(status_code=400, detail='Not valid JSON')

    if not isinstance(body, dict):
        raise HTTPException(status_code=422, detail=[{'field': None, 'message': 'Not Valid JSON Object'}])
    
    try:
        BOOKS[book_id] = Book.model_validate(body).model_dump()
    except ValidationError as e:
        raise HTTPException(status_code=422, detail=format_validation_error(e))
    return serialize_book(book_id)

@app.delete('/books/{book_id}', status_code=204)
async def delete_book(book_id: int):
    if book_id not in BOOKS:
        raise HTTPException(status_code=404, detail='Book Does Not Exist')
    del BOOKS[book_id]
