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
insert_tuple = ('Book Title 1', 'Book Author 1', 2020, 19.20,)
conn.execute(insert_query_1, insert_tuple)
# An uncommitted pending operation is discarded if there is a crash
conn.commit()

raise ValueError

insert_query_2 = '''
INSERT INTO books(
    title, author, year, price
)
VALUES(
    ?, ?, ?, ?
)
'''
insert_tuple = ('Book Title 2', 'Book Author 2', 2022, 109.20,)
conn.execute(insert_query_2, insert_tuple)
conn.commit()

conn.close()
