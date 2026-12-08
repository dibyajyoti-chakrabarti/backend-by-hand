from fastapi import FastAPI, HTTPException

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

@app.get('/books')
async def get_book_list():
    response = []
    for book_id, book_details in BOOKS.items():
        item = book_details.copy()
        item['book_id'] = book_id
        response.append(item)
    return response

@app.get('/books/{book_id}')
async def get_particular_book(book_id: int):
    if book_id not in BOOKS:
        raise HTTPException(status_code=404, detail='No such book.')
    return BOOKS[book_id]
