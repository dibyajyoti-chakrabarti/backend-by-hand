from fastapi import FastAPI, HTTPException, Request
from datetime import datetime
import math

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
MAX_STRING_LENGTH = 40
MAX_BOOK_PRICE = 1000000.0

app = FastAPI()
curr_id = len(BOOKS)+1

# A helper function to help give a standardized response
def serialize_book(book_id):
    book = BOOKS[book_id].copy()
    book['book_id'] = book_id
    return book

# A helper function to validate a book (from a request)
def validate_book(book):
    # Anything other than dict is not fine
    if not isinstance(book, dict):
        # A JSON object is strictly an unordered collection of "key": value pairs enclosed in {}
        raise HTTPException(status_code=422, detail='Not Valid JSON Object')
    
    # Check if there are exactly the required fields in the body
    # Let's use sets for this
    REQUIRED_FIELDS = {'title', 'author', 'year', 'price'}
    missing_fields = REQUIRED_FIELDS - book.keys()
    unknown_fields = book.keys() - REQUIRED_FIELDS
    # If there are missing or unknown fields- we have a problem
    if len(missing_fields) or len(unknown_fields):
        raise HTTPException(status_code=422, detail='Missing Or Unknown Fields')

    # Type-checking each field of the body
    book_title, book_author, book_year, book_price = book['title'], book['author'], book['year'], book['price']
    if (not isinstance(book_title, str) or 
        not isinstance(book_author, str) or 
        isinstance(book_year, bool) or not isinstance(book_year, int) or 
        isinstance(book_price, bool) or not isinstance(book_price, (float, int))):
        raise HTTPException(status_code=422, detail='One Or More Fields Of Wrong Type')
    
    # Check Author and Title Content
    # If you're stripping the title and the author, remember to push the stripped value only to the final response
    book_title, book_author = book_title.strip(), book_author.strip()
    book['title'], book['author'] = book_title, book_author

    # Check the length of tile/ author
    # Be explicit who was at fault
    if (len(book_title) > MAX_STRING_LENGTH or not len(book_title)) and (len(book_author) > MAX_STRING_LENGTH or not len(book_author)):
        raise HTTPException(status_code=422, detail='Title And Author Lengths Are Invalid')
    elif len(book_title) > MAX_STRING_LENGTH or not len(book_title):
        raise HTTPException(status_code=422, detail='Title Length Is Invalid')
    elif len(book_author) > MAX_STRING_LENGTH or not len(book_author):
        raise HTTPException(status_code=422, detail='Author Length Is Invalid')
    
    # Check if price is valid
    # First check whether the price is finite or not
    if book_price > MAX_BOOK_PRICE or not math.isfinite(book_price) or book_price < 0:
        raise HTTPException(status_code=422, detail='Invalid Book Price')
    
    # Check if year is valid
    # Use datetime.now().year because the upper-bound should not stop working in the future
    if book_year < 1800 or book_year > datetime.now().year:
        raise HTTPException(status_code=422, detail='Invalid Publish Year')

    # Return the validated book in the end
    return book
    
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

    # Insert the book into the static dictionary if the book is valid
    BOOKS[curr_id] = validate_book(body)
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

    BOOKS[book_id] = validate_book(body)
    return serialize_book(book_id)

@app.delete('/books/{book_id}', status_code=204)
async def delete_book(book_id: int):
    if book_id not in BOOKS:
        raise HTTPException(status_code=404, detail='Book Does Not Exist')
    del BOOKS[book_id]
