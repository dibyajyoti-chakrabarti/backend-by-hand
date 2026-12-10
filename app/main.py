from fastapi import FastAPI, HTTPException, Request

app = FastAPI()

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
curr_id = len(BOOKS)+1

# A helper function to help give a standardized response
def serialize_book(book_id):
    book = BOOKS[book_id].copy()
    book['book_id'] = book_id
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
        raise HTTPException(status_code=404, detail='No such book.')
    return serialize_book(book_id)

@app.post('/books', status_code=201)
async def post_book(request: Request):
    global curr_id

    body = await request.json()
    BOOKS[curr_id] = body
    curr_id+=1
    
    return serialize_book(curr_id-1)
