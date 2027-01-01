from pathlib import Path
import psycopg
from psycopg.rows import dict_row

CONNECTION_STRING = 'host=localhost port=5432 dbname=postgres user=postgres password=bbh-dev'
with psycopg.connect(CONNECTION_STRING) as conn:
    create_query = '''
    CREATE TABLE IF NOT EXISTS schema_migrations (
        filename TEXT PRIMARY KEY,
        time TIMESTAMPTZ DEFAULT now()
    )
    '''
    conn.execute(create_query)

    select_query = '''
    SELECT filename FROM schema_migrations
    '''
    cur = conn.cursor(row_factory=dict_row)
    cur.execute(select_query)
    rows = cur.fetchall()

    applied = [row['filename'] for row in rows]

    migration_dir = Path('migrations')

    for file in sorted(migration_dir.glob('*.sql')):
        if file.name not in applied:
            print(f'apply {file.name}')
            sql = file.read_bytes()
            conn.execute(sql)

            # Record that the migration was run
            insert_query = '''
            INSERT INTO schema_migrations (
                filename
            )
            VALUES (
                %s
            )
            '''
            conn.execute(insert_query, (file.name,))
            conn.commit()
        else:
            print(f'skip {file.name}')

