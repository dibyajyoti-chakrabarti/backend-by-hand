from psycopg_pool import ConnectionPool

CONNECTION_STRING = 'host=localhost port=5432 dbname=postgres user=postgres password=bbh-dev'
pool = ConnectionPool(CONNECTION_STRING)

try:
    with pool.connection() as conn:
        insert_query_ghost = '''
        INSERT INTO books(
            title, author, year, price
        )
        VALUES(
            %s, %s, %s, %s
        )
        '''
        insert_tuple_ghost = ('Ghost Title', 'Ghost Author', 2010, 13.26,)

        conn.execute(insert_query_ghost, insert_tuple_ghost)

        raise ValueError
except Exception as e:
    print(e)

with pool.connection() as conn:
    select_query = '''
    SELECT * FROM books
    '''
    cursor = conn.execute(select_query)
    for row in cursor.fetchall():
        print(row)
