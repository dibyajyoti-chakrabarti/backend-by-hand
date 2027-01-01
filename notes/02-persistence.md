# Component 2: Persistence

The books API moved from a dict in memory to a real database: SQLite with raw SQL, then
Postgres, then migrations, then an ORM. The app is `app/main.py`, the migrations are in
`alembic/versions/`, and the experiments are in `labs/02-persistence/`.

## The short version

- A change is only pending until `commit()`. A crash before that throws it away.
- Never build SQL out of user input. Send values separately, as parameters.
- Without `ORDER BY`, the database promises no order, so pages can overlap or skip rows.
- Borrow connections from a pool instead of opening one per request.
- A schema change needs a record that it ran. That is what a migration tool adds.
- An ORM still sends SQL. Turn on its log and read it.
- Use one session per request, so everything in that request works on the same object.

## 1. First steps with SQLite

The first script connects, creates a table, inserts a row, commits and selects. The second
run printed two rows, with ids 1 and 2, so the data survives between runs.

- Without `IF NOT EXISTS`, the second run crashed: `table books already exists`.
- The insert was once written before the create. It only worked because `books.db` already
  had the table. A fresh database file is the real test of statement order.
- `book_id` fills itself, because `INTEGER PRIMARY KEY` is an alias for SQLite's `rowid`.
  `AUTOINCREMENT` only stops ids from being reused after deletes.

## 2. Moving the routes off the dict

The five routes moved one at a time, and the ones still on the dict stayed broken until
their turn.

| Route | SQL | Worth remembering |
|---|---|---|
| GET one | `SELECT ... WHERE book_id = ?` | `row_factory = sqlite3.Row` lets a row become a dict |
| GET list | `SELECT *`, then `fetchall()` | One connection for the whole list, not one per book |
| POST | `INSERT` | The value order must match the column list. Read `cursor.lastrowid` right after your own insert. |
| PUT | `UPDATE ... WHERE book_id = ?` | Without the `WHERE`, every row is overwritten |
| DELETE | `DELETE ... WHERE book_id = ?` | No return value, so the 204 stays |

**The first real proof of persistence:** POST gave book 2, I restarted Uvicorn, and GET
`/books/2` returned the same book.

## 3. SQL injection, tried on my own code

The author filter was written twice, and both got the same input: `' OR 1=1 --`

| Version | What the database saw | Result |
|---|---|---|
| f-string | `WHERE author LIKE '%' OR 1=1 --%'` | All 5 books |
| `LIKE ?` with a parameter | The input as plain text to search for | `[]` |

In the first version, the quote closed the text early, `OR 1=1` is always true, and `--`
commented out the rest. In the second, the SQL and the values travel separately, so a
value is never read as SQL. The same input still returns `[]` with the ORM.

## 4. Filters and paging in SQL

At first Python loaded every row and filtered them. Now the database does it.

**Filters.** Keep two lists, one of conditions and one of values, in the same order. Join
the conditions with `AND`, and add `WHERE` only if there are any. Only fixed text goes into
the SQL string.

The `q` search needs parentheses, `(author LIKE ? OR title LIKE ?)`, because `AND` binds
tighter than `OR`. Without them, `q` would loosen the other filters.

**Paging.** `ORDER BY book_id LIMIT ? OFFSET ?`, with `limit` first and then `skip`.

**Bad values.** SQLite treats a negative `LIMIT` as no limit, and a negative `OFFSET` as 0.
`Query(ge=0)` on `skip` and `Query(ge=0, le=100)` on `limit` make FastAPI reject them first.
Defaults only apply when a parameter is missing. Bad values are not reset to them.

| Test | Result |
|---|---|
| `author=weir`, `max_price=15` | Book 5 |
| `q=the`, `min_year=2015` | Book 1 only |
| No filters | All 5 books |
| `skip=1`, `limit=2` | Books 2 and 3 |
| `limit=-1`, `skip=-1`, `limit=101` | 422 each |

## 5. Transactions

In my words: a query goes to a pending state, and becomes persistent only when committed. If
the script crashes while it is pending, it is thrown away.

| Experiment (`transactions.py`) | What was saved |
|---|---|
| Insert A, crash, insert B, commit | Nothing. I predicted one book would survive. |
| Insert A, **commit**, crash, insert B | Only A |
| Insert A, crash, `rollback()` in the `except`, then insert C and commit | Only C, with id 1 |
| The same, using `with conn:` | Only C |

- `commit()` saves everything pending at that moment, not just the first statement.
- A rollback after a commit cannot undo what was committed.
- `with conn:` commits if the block succeeds and rolls back if it raises. It does **not**
  close the connection.
- After a caught error and a rollback, the connection keeps working.

## 6. Postgres

Postgres 18 runs in Docker as `bbh-postgres`, on `127.0.0.1:5432`. The **image** is the
template, the **container** is the running server, and the **volume** (`pgdata`) keeps the
data if the container is deleted. The volume is mounted at `/var/lib/postgresql` inside the
container. On the host it is under `/var/lib/docker/volumes/pgdata/_data`.

`psql` through `docker exec` needed no password, because it uses a Unix socket inside the
container. The Python app connects over TCP, so it does.

What changed in the code:

| | SQLite (`sqlite3`) | Postgres (`psycopg`) |
|---|---|---|
| Placeholder | `?` | `%s` |
| Id of a new row | `cursor.lastrowid` | `RETURNING book_id` |
| Search that ignores case | `LIKE` | `ILIKE` (`LIKE` is case sensitive) |
| `CREATE TABLE` | Takes effect at once | Pending until `commit()` |

### Connection pooling

At first every request opened and closed its own connection, and a query that raised
skipped `conn.close()`, which leaked it. A `ConnectionPool` fixed both. At the end of a
`with pool.connection()` block, the connection goes back to the pool. It commits on success
and rolls back on an error.

`pool_rollback.py` confirmed it: insert, then raise, and the row was not saved.
`pg_stat_activity` showed the connections staying open and idle between requests.

The app no longer uses this pool, because SQLAlchemy's engine pools connections itself.

## 7. Migrations

### By hand first

1. `001_create_books.sql` took over creating the table, so the app no longer does it at
   startup. It worked, but the database kept no record that the file had run.
2. A `schema_migrations` table added that record. Its primary key is the filename, so the
   same file cannot be recorded twice.
3. `migrate.py` ran each unrecorded file in name order, then recorded it. Before the
   recording was added, it "applied" every file on every run, and `IF NOT EXISTS` hid the
   problem.
4. On a new database it failed with `UndefinedTable`, until it created `schema_migrations`
   itself.

**When one file fails.** A deliberately broken `003` showed why each file needs its own
commit:

| Commits | After `003` failed |
|---|---|
| One for the whole run | `002` was undone too |
| One after each file and its record | `002` stayed, and `003` left no trace |

**Adding a column.** `ALTER TABLE books ADD COLUMN isbn TEXT` gave old rows `"isbn": null`
with no change to the app, because the routes used `SELECT *`.

### Then Alembic

Alembic does the same job. Each revision names the one before it in `down_revision`, which
makes a chain. The database stores its current place in `alembic_version`. An empty
`alembic_version` means no revision is applied.

| Command | What it does |
|---|---|
| `alembic current` | Shows the current revision |
| `alembic upgrade head` | Applies everything up to the newest revision |
| `alembic downgrade -1` | Steps back one |
| `alembic downgrade base` | Steps back to before the first one |
| `alembic stamp head` | Records the newest revision **without running it** |

- **Adopting the real database:** it already had the tables, so `stamp head` recorded that,
  and `upgrade head` then did nothing. `migrate.py`, `migrations/` and `schema_migrations`
  were removed.
- **A downgrade that lied:** my `downgrade()` built the SQL but never called `op.execute`.
  Alembic recorded the step back while the column stayed. `stamp head` corrected the record,
  and the fixed downgrade then removed only `isbn`.

There are three revisions: create `books`, add `isbn`, and make title, author, year and price
`NOT NULL` (`2fb26a86c250`).

## 8. The ORM (SQLAlchemy)

A class describes the existing table. It is called `BookRow`, to keep it apart from the
Pydantic `Book`. The log shows the SQL it sends.

| Route | How | What the log showed |
|---|---|---|
| GET one | `session.get(BookRow, id)`, which gives `None` if missing | Every column is named, instead of `SELECT *` |
| POST | Add, then commit. Without the commit, the insert is discarded. | `INSERT ... RETURNING books.book_id`, the same trick as my raw SQL |
| PUT | Load, assign, commit. There is no update query to write. | An identical second PUT sent **no** `UPDATE`, because nothing had changed |
| DELETE | Get, delete, commit | 204, then 404 |
| GET list | `select()` with `where`, `or_`, `ilike`, `order_by`, `limit`, `offset` | One `SELECT`, with the values as parameters |

**N+1 queries.** Calling `serialize_book` for each book in the list would have meant one
query for the list and one more per book. The dicts are built from the loaded objects
instead.

### One session per request

GET one was sending two identical `SELECT`s. `require_book` and `serialize_book` each opened
their own session, and a session only remembers what it loaded itself.

Now `get_session` is a dependency that uses `yield`, and FastAPI calls it once per request.
`require_book` returns the loaded `BookRow`, and GET, PUT and DELETE work on that same object
with no second lookup. The `book_id` still comes from the path, because FastAPI reads the
dependency's own parameters.

## Gotchas

- **Old code still running:** Uvicorn without `--reload` keeps serving the old code after an
  edit. It once hid a missing `isbn` key.
- **Missing brackets do nothing:** `conn.commit` and `session.delete` without `()` or
  arguments call nothing and raise no error.
- **A bare `except` hid a wrong placeholder,** and would have made the rollback test look
  like it passed. Print the error.
- **A cursor is never `None`.** Only `fetchone()` returns `None`, and it must run before
  `conn.close()`. A fetched row stays usable afterwards.
- **A `?` inside quotes is just a question mark.** Put the `%` signs in the value, and add no
  other quotes.
- **`LIKE` has no `IS` before it.**
- **Tuples cannot be appended to,** so build the parameters as a list. An empty list is fine
  when the query has no `?`.
- **`lastrowid` is 0** when there was no insert (Python 3.14; older docs say `None`).
- **Relative paths start from the terminal's folder,** not the script's. `bookstore.db` once
  ended up in `app/`. Start the app from the repo root.
- **zsh needs quotes:** `pip install "psycopg[binary]"`

## Still open

- **Blocking calls:** the `async def` routes make blocking database calls on the event loop.
- **Numbers that are too big:** `skip=99999999999999999999` gives a 500, because `skip` has no
  upper bound. A huge `min_year` or `book_id` has not been tested.
- **Password in the code:** it is written in `app/main.py` and `alembic.ini`.
- **`isbn` cannot be set** through POST or PUT yet.
- **Repeat DELETE:** it gives 404, because `require_book` runs first. Decide whether it should
  be 204.
- **The `pg_sleep` experiment** is not done.

---

Polished on 2027-01-02. The original log: `git show d47e4e9:notes/02-persistence.md`
