import sqlite3

conn = sqlite3.connect('bookstore.db')

insert_query = '''
INSERT INTO books (
    title, author, year, price
)
VALUES (
    ?, ?, ?, ?
)
'''
insert_tuple = ('The Midnight Library', 'Matt Haig', 2020, 14.99,)

conn.execute(insert_query, insert_tuple)
conn.commit()

conn.close()
