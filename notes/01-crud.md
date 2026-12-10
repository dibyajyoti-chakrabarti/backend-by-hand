We can send `POST` requests to a server using `curl` as well using the following command:
```
curl -v -X POST http://127.0.0.1:8000/hello
```
The `-X POST` sets the method word in the request line to POST.

2026-12-08, step 1: hello world
- GET /hello 200, GET /echo 404, POST /hello 405 with allow: GET. All verified with curl -v.
- Who sends what: uvicorn owns the socket and HTTP parsing and turns bytes into an ASGI call. Starlette (under FastAPI) does routing and sends 404 and 405. FastAPI turns my returned dict into JSON with a default 200.
- My first guess was that uvicorn sent 404/405. Wrong: uvicorn only sees app(scope, receive, send) and cannot know the routes. Proof: the JSON {"detail": ...} body and the allow header.
- Uvicorn's own responses: plain-text 400 for bytes that are not valid HTTP (before the app is called).
- Unlike my component 0 server, uvicorn keeps the connection open (keep-alive), lowercases header names, and fills in content-length, date and server.
- A venv cannot be moved or renamed: absolute paths are baked in. Recreate it instead.
- Open: why async def for the route, and what changes with plain def?
- To check sometime: what uvicorn does with an oversized header (431?), idle and slow clients (408?), many clients at once (threads vs event loop).

2026-12-08, step 2: fetch one book by id
- Resource is books (title, author, year, price), kept in a module-level dict keyed by int id.
- GET /books lists with filters (author, max_price, min_year, q) and skip/limit pagination, all as query params.
- To take care of in component 2: skip/limit pagination only works because a dict keeps insertion order. SQL gives no order guarantee without ORDER BY, so pages can shuffle.
- /books/abc and /books?max_price=cheap both give 422. FastAPI reads the type hints (book_id: int, max_price: float), converts and validates before calling my function, so my function never ran. This is the validation step 4 does by hand.
- To take care of in step 4: skip and limit accept negative numbers (?skip=-1 returns the last book through Python's negative slicing) and limit has no upper cap.
- Both endpoints now return the same book shape (with book_id) through one helper.
- To take care of: price is a float.

2026-12-09, step 3: create a book
- POST /books reads the raw body with await request.json(), stores it under the next counter id, and returns 201.
- With no validation, {"foo": 1} was accepted with 201. The write succeeded and the later GETs broke. Bad input is cheapest to stop at the door: once it is stored, every reader has to deal with it.
- A counter never reuses an id after a delete (max+1 would). It resets on restart, which is fine while data is in memory.
- Plan changed: hand validation (agenda step 4) is done now, before update and delete, so PUT can reuse the same check.
 Floats cannot hold most decimal money values exactly (18.50 already comes back as 18.5). Fix before component 9 payments: integer cents or Decimal.

2026-12-10, step 4: hand validation of POST /books
- Python's json accepts NaN and Infinity. NaN passes every < or > check (all NaN comparisons are False), gets stored, and then Starlette refuses to serialize it: the POST and every later GET /books return 500.
- bool is a subclass of int, so isinstance(True, int) is True. "price": true was stored as 1.
- Bytes that are not UTF-8 raise UnicodeDecodeError, not JSONDecodeError. Both are ValueError subclasses.
- math.isfinite on a huge JSON integer (400 digits) raises OverflowError, so a 500. Comparing that int to MAX_BOOK_PRICE first is exact and never overflows; the order of the price checks matters.
- Malformed JSON gets 400 (bad syntax); JSON that parses but breaks the rules gets 422.
- Verified with curl: a valid book gets 201, NaN gets 422, the 400-digit price gets 422.
