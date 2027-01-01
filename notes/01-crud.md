# Component 1: CRUD API (in-memory)

A FastAPI backend for books (title, author, year, price), kept in a dict in memory. The
input was first validated by hand, then with Pydantic. The code is in `app/main.py`,
which has since moved on to a database (component 2).

## The short version

- Uvicorn handles the socket and the HTTP, Starlette does the routing, and FastAPI turns
  Python values into JSON and checks the input.
- Stop bad input at the door. Once it is stored, every reader has to deal with it.
- 400 means the JSON is broken. 422 means the JSON is fine but breaks the rules.
- Hand validation has many holes you only find by trying odd input: NaN, `true` as a
  number, 400-digit integers.
- Pydantic puts all the rules in one place and reports every error at once.
- `Depends()` runs shared checks before the route. It also changes which error wins.
- Testing only the error case is not enough. Read the successful response too.

## 1. Who does what

| Layer | Its job | What it sends by itself |
|---|---|---|
| Uvicorn | Owns the socket, parses HTTP, turns bytes into an ASGI call | A plain-text 400 for bytes that are not valid HTTP, before the app is called |
| Starlette (under FastAPI) | Routing | 404 and 405 |
| FastAPI | Turns the returned dict into JSON, with a default 200 | 422 for bad input |

**I first guessed that Uvicorn sent the 404 and 405.** It cannot: it only sees
`app(scope, receive, send)` and knows nothing about the routes. The JSON
`{"detail": ...}` body and the `allow` header are the proof.

The hello world test: GET `/hello` gave 200, GET `/echo` gave 404, and POST `/hello` gave
405 with `allow: GET`.

Unlike the component 0 server, Uvicorn keeps the connection open (keep-alive), lowercases
header names, and fills in `content-length`, `date` and `server`.

To send a POST with curl, `-X` sets the method word in the request line:

```bash
curl -v -X POST http://127.0.0.1:8000/hello
```

## 2. The routes

| Route | Success | Failure |
|---|---|---|
| GET `/books` | 200, a list | 422 for a bad filter |
| GET `/books/{book_id}` | 200 | 404 if missing, 422 if the id is not a number |
| POST `/books` | 201 | 422 |
| PUT `/books/{book_id}` | 200 | 404 if missing, 422 for a bad body |
| DELETE `/books/{book_id}` | 204, no body | 404 if missing |

**Reading.** The list takes filters (`author`, `max_price`, `min_year`, `q`) and paging
(`skip`, `limit`) as query parameters. Both GET routes build a book through one helper, so
the shape is always the same.

`/books/abc` and `/books?max_price=cheap` both give 422. FastAPI reads the type hints
(`book_id: int`, `max_price: float`) and converts the values before calling the function,
so the function never runs.

**Creating.** The server picks the id from a counter. After deleting book 3, the next POST
got id 4, because a counter never reuses an id. Using `max + 1` would. The counter resets
on restart, which is fine while the data is in memory.

**Updating.** PUT only replaces books that exist. If it could create a book at an id chosen
by the client, that id could later collide with the counter. The id belongs in the URL
only, so `book_id` in the body gets 422.

**Deleting.** A second DELETE of the same book gives 404, and DELETE is still idempotent.
Idempotency is about the state of the server afterwards, not about the response. A 204
must not carry a body, so there is no `content-length`. FastAPI still sends
`content-type: application/json`, which is harmless.

## 3. Validation by hand

With no validation, `{"foo": 1}` was accepted with a 201. The write worked, and the later
GETs broke. So validation moved ahead of update and delete in the plan, and POST and PUT
shared one `validate_book()` helper. Each route read its own JSON, and the helper only
judged the data.

What odd input showed:

| Input | What happened | Why |
|---|---|---|
| `NaN` as a price | It was stored, then the POST and every later GET `/books` gave 500 | Python's `json` accepts `NaN` and `Infinity`. Every comparison with NaN is `False`, so it passes any `<` or `>` check. Starlette then refuses to send it. |
| `"price": true` | Stored as 1 | `bool` is a subclass of `int`, so `isinstance(True, int)` is `True` |
| Bytes that are not UTF-8 | `UnicodeDecodeError`, not `JSONDecodeError` | They are different errors, both subclasses of `ValueError` |
| A 400-digit integer price | `math.isfinite` raised `OverflowError`, so a 500 | It converts to float first |
| A huge **negative** integer price | The same 500, found days later | The `< 0` check came after `math.isfinite` |

**Order matters for the last two.** Comparing a huge integer with `MAX_BOOK_PRICE` or 0 is
exact and never overflows, and `or` stops at the first `True`. So the cheap, exact
comparisons go before anything that converts to float.

After the fixes, a valid book got 201, and NaN and the 400-digit price both got 422. A
rejected PUT left the book unchanged.

## 4. Pydantic instead

By default Pydantic is **lax** and converts instead of rejecting: `true` became 1,
`"1999"` became 1999, `"12.5"` became 12.5, and extra fields were silently ignored.

To match the hand rules, the model uses `strict=True`, `extra='forbid'`,
`str_strip_whitespace=True` and `Field(min_length, max_length, ge, le)`. The `ge` and `le`
bounds already reject NaN and both infinities. Strict mode still accepts the int 10 for a
float price, and stores 10.0.

**A bound that goes stale.** `Field(le=datetime.now().year)` is worked out once, when the
class is defined, so it freezes when the server starts. A `field_validator` runs on every
validation, so the year stays current.

**An empty `loc`.** `e.errors()` is a list of dicts with `type`, `loc`, `msg`, `input`,
`ctx` and `url`. `loc` is the path to the bad field. When the whole body is wrong (a list
or a number), `loc` is empty, so `entry['loc'][0]` raised `IndexError` and gave a 500. An
`isinstance(body, dict)` check before `model_validate` fixed it.

### Letting FastAPI do it: `book: Book`

Declaring `book: Book` as a parameter replaced the body read, the JSON parse, the dict
check and the code that built 422 errors. The model became the only place the rules live,
and `validate_book()` was deleted.

| | By hand | With `book: Book` |
|---|---|---|
| Malformed JSON | 400 | 422 `json_invalid`, with `loc` `["body", 10]` (10 is the position of the error) |
| Errors reported | Only the first | All at once, `extra_forbidden` included |
| Error shape | A list of `{field, message}` (the version with Pydantic called by hand) | FastAPI's own: `type`, `loc`, `msg`, `input`, `ctx`. The field name is the last item in `loc`. |
| A list as the body | Needed a check | One error, `model_attributes_type`, with `loc` `["body"]` |
| `Content-Type: text/plain` | Ignored, and the JSON was parsed anyway | 422 `model_attributes_type`. FastAPI only parses JSON when the header says JSON. |

## 5. Sharing checks with `Depends()`

The repeated "does this book exist, else 404" check became `require_book(book_id)`. First
it was a plain function call. It returned nothing and only raised, so routes needed no
`if`. Then GET, PUT and DELETE used it through `Depends()`. FastAPI fills its `book_id`
from `{book_id}` in the path by name, and passes what it returns to the route.

### Which error wins: 404 or 422?

For a PUT with a missing id **and** a bad body, the answer changed twice:

| Version | Result | Why |
|---|---|---|
| Checks by hand | 404 | The 404 check ran before the body was read |
| `book: Book`, with `require_book` called in the route | 422 | The body is validated before the function runs |
| `require_book` through `Depends()` | 404 | Dependencies run before the body is checked against the model |

Malformed JSON still gives 422 in the last version, because the raw JSON is parsed before
any dependency runs.

## Gotchas

- **A bug that only the response showed:** PUT returned old data because it stored the book
  under `BOOKS[curr_id]` instead of `BOOKS[book_id]`. Testing only the 422 would have
  missed it.
- **A badly built test proves nothing:** a curl with two `Content-Type` headers got 201,
  because the `application/json` one won. With one header, the result was 422.
- **Types matter in a dependency:** without a type, `book_id` arrives as a string, so a
  lookup with int keys always gives 404.
- **Parameter order:** a parameter with no default cannot follow one that has a default, so
  `put_book` takes `book` first.
- **A venv cannot be moved or renamed.** Its absolute paths are baked in, so make a new one.

## Decisions

- No duplicate check, so no 409. Posting the same book twice creates two entries.
- PUT never creates a book.
- Pydantic replaced the hand validation completely, to keep the code clean.

## Closed in component 2

- Paging relied on a dict keeping its order. SQL promises no order, so the query now has
  `ORDER BY`.
- `?skip=-1` returned the last book (Python's negative slicing), and `limit` had no cap.
  Both are now bounded.
- `require_book` now returns the book itself, so routes do not look it up twice.

## Still open

- **Price is a float.** Floats cannot hold most decimal money values exactly, and
  18.50 already comes back as 18.5. Move to integer cents or `Decimal` before component 9
  (payments).
- **`async def` or plain `def` for routes?** What changes between them? It matters more now
  that the routes make blocking database calls.
- **How does Uvicorn behave at the edges?** An oversized header (431?), slow or idle clients
  (408?), and many clients at once (threads or event loop).

---

Polished on 2027-01-02. The original log: `git show 2875930:notes/01-crud.md`
