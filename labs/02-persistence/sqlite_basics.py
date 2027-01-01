import sqlite3

conn = sqlite3.connect('books.db')

# REAL is for floats
# The IF NOT EXISTS makes sure that the query runs only when the table truly doesn't exist
create_query = '''
CREATE TABLE IF NOT EXISTS books(
    book_id INTEGER PRIMARY KEY,
    title TEXT,
    author TEXT,
    year INTEGER,
    price REAL
)
'''
conn.execute(create_query)

# Insert Values into the books table
insert_query = '''
INSERT INTO books(
    title, author, year, price
)
VALUES(
    ?, ?, ?, ?
)
'''
insert_tuple = ('Book Title', 'Book Author', 2020, 19.20,)
conn.execute(insert_query, insert_tuple)
conn.commit()

# Select rows from the books table
select_query = '''
SELECT * FROM books
'''
cursor = conn.execute(select_query)
print(cursor.fetchall())

conn.close()
