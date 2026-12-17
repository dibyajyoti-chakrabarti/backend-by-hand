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

2026-12-10, step 5: update a book
- Validation moved into a validate_book helper so POST and PUT share it. Reading the JSON stays in each route; the helper only judges the data.
- PUT only replaces existing books (404 otherwise). Ids come from the server counter, so letting PUT create a book at a client-chosen id could later collide with the counter.
- The 404 check runs before the body is read, so a missing book with a bad body gets 404, not 422.
- book_id in the body gets 422 (unknown field): the id lives in the URL only.
- Verified with curl: valid replace, 404 on a missing id, 422 leaves the book unchanged, book_id in the body gets 422.

2026-12-10, step 6: delete a book
- DELETE returns 204 with no body; a missing id returns 404.
- A second DELETE on the same id gets 404. DELETE is still idempotent: idempotency is about the state on the server after the request, not the response.
- The 204 response has no content-length (a 204 must not carry a body), but FastAPI still sends content-type: application/json from its default JSON response class. Harmless.
- Verified with curl: 204, then 404 on the repeat, 404 for id 999, and GET on the deleted id gets 404.
- After deleting book 3, a POST got id 4: the counter never reuses a deleted id.
- Decided: no duplicate detection, so no 409. Two POSTs of the same book create two entries.

2026-12-14
- A huge negative integer price still reached math.isfinite and overflowed, because the < 0 check came after it. Fixed by checking < 0 first. or stops at the first True, so cheap exact comparisons go before anything that converts to float.
- Left as is for now: negative skip/limit and no max limit on GET /books.

2026-12-17, step 5: Pydantic
- Lax mode converted instead of rejecting: true became 1, "1999" became 1999, "12.5" became 12.5, and an extra field was silently ignored.
- Book model matches the hand rules: strict=True, extra='forbid', str_strip_whitespace=True, Field(min_length, max_length, ge, le). ge/le already reject nan, inf and -inf.
- e.errors() is a list of dicts with type, loc, msg, input, ctx, url. loc is a path: one value for a flat model, empty when the whole input is wrong (a list or number body), which made entry['loc'][0] raise IndexError and return 500.
- Fixed with an isinstance(body, dict) guard before model_validate.
- Error shape decided: detail is always a list of {field, message}, field is None when no single field is at fault. format_validation_error builds it once for POST and PUT.
- Field(...) arguments run once when the class is defined, so a bound that depends on the current date goes stale. A field_validator on year runs on every validation and calls datetime.now().year.
- Bug caught by reading the response: PUT returned old data because it stored under BOOKS[curr_id] instead of BOOKS[book_id]. The 422 test alone would not have shown it.
- Decided: delete validate_book() and keep the server code clean. Open: the non-object detail literal is still written in both POST and PUT.

2026-12-17, step 5: Pydantic replaces validate_book()
- Book model (strict, extra forbid, strip) replaces the hand checks. POST and PUT both use it; validate_book() and import math are gone.
- Field(le=datetime.now().year) is evaluated once at import, so it freezes at server start. A field_validator runs on every validation, so the year bound stays current.
- A non-object body (a list, a number) gives a model-level error with an empty loc, so loc[0] would raise IndexError. Handled by checking for dict before the model.
- Pydantic reports all field errors at once; the hand validator stopped at the first.
- Still to compare: POST and PUT repeat parse JSON, check dict, validate. Taking `book: Book` as a parameter lets FastAPI do all of it, but malformed JSON then gets 422 instead of 400.
