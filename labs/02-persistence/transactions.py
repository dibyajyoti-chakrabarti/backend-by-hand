import sqlite3

conn = sqlite3.connect('transactions.db')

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

insert_query_1 = '''
INSERT INTO books(
    title, author, year, price
)
VALUES(
    ?, ?, ?, ?
)
'''
insert_tuple_1 = ('Book Title 1', 'Book Author 1', 2020, 19.20,)

insert_query_2 = '''
INSERT INTO books(
    title, author, year, price
)
VALUES(
    ?, ?, ?, ?
)
'''
insert_tuple_2 = ('Book Title 2', 'Book Author 2', 2022, 109.20,)

insert_query_3 = '''
INSERT INTO books(
    title, author, year, price
)
VALUES(
    ?, ?, ?, ?
)
'''
insert_tuple_3 = ('Book Title 3', 'Book Author 3', 1999, 87.20,)

try:
    # Automatically raise rollback() if exiting with block due to error
    with conn:
        conn.execute(insert_query_1, insert_tuple_1)
        raise ValueError
        conn.execute(insert_query_2, insert_tuple_2)
except Exception:
    pass

conn.execute(insert_query_3, insert_tuple_3)
conn.commit()

select_query = '''
SELECT * FROM books
'''
cursor = conn.execute(select_query)
for row in cursor.fetchall():
    print(row)

conn.close()
