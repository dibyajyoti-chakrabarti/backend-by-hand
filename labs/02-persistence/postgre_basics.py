import psycopg

connection_string = 'host=localhost port=5432 dbname=postgres user=postgres password=bbh-dev '
conn = psycopg.connect(connection_string)

conn.close()
