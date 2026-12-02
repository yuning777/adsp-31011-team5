import os
import sys
import psycopg2

conn = psycopg2.connect(
    host=os.environ.get("PGHOST", "34.58.3.168"),
    port=5432,
    dbname="hotzone",
    user="postgres",
    password=os.environ["PGPASSWORD"],
)
conn.autocommit = True

with conn.cursor() as cur:
    for path in sys.argv[1:]:
        with open(path) as f:
            cur.execute(f.read())
        print("ran", path)

    cur.execute("""
        select table_name
        from information_schema.tables
        where table_schema = 'public'
        order by table_name
    """)
    print("tables:", [r[0] for r in cur.fetchall()])

conn.close()