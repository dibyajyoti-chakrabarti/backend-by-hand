import psycopg

connection_string = 'host=localhost port=5432 dbname=postgres user=postgres password=bbh-dev '
conn = psycopg.connect(connection_string)

# We changed the schema of book_id and price slightly for PostgreSQL
create_query = '''
CREATE TABLE IF NOT EXISTS books(
    book_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    title TEXT,
    author TEXT,
    year INTEGER,
    price DOUBLE PRECISION
)
'''
conn.execute(create_query)
# PostgreSQL puts CREATE queries to pending state as well so need commit()
conn.commit()

insert_query = '''
INSERT INTO books (
    title, author, year, price
)
VALUES (
    %s, %s, %s, %s
)
'''
insert_tuple = ('Book Title', 'Author Name', 2001, 28.13,)
conn.execute(insert_query, insert_tuple)
conn.commit()

select_query = '''
SELECT * FROM books
'''
rows = conn.execute(select_query).fetchall()
print(rows)

conn.close()
