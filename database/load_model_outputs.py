"""Load model outputs into Cloud SQL so the Tableau dashboard reads from the database."""
import io
import os

import pandas as pd
import psycopg2

FILES = {
    "demand_predictions": "model/outputs/tableau_demand_predictions.csv",
    "model_comparison": "model/outputs/test_model_comparison.csv",
}


DATE_COLUMNS = {"timestamp": "%Y-%m-%d %H:%M:%S", "pickup_date": "%Y-%m-%d"}


def prepare(df):
    # only convert the known date columns; day_of_week stays as text
    for c, fmt in DATE_COLUMNS.items():
        if c in df.columns:
            df[c] = pd.to_datetime(df[c], format=fmt)
    return df


def pg_type(s):
    if pd.api.types.is_bool_dtype(s):
        return "boolean"
    if pd.api.types.is_integer_dtype(s):
        return "bigint"
    if pd.api.types.is_float_dtype(s):
        return "double precision"
    if pd.api.types.is_datetime64_any_dtype(s):
        v = s.dropna()
        return "date" if (v.dt.normalize() == v).all() else "timestamp"
    return "text"


def load(cur, table, path):
    df = prepare(pd.read_csv(path))
    cols = ", ".join(f'"{c}" {pg_type(df[c])}' for c in df.columns)
    cur.execute(f"drop table if exists {table}")
    cur.execute(f"create table {table} ({cols})")
    buf = io.StringIO()
    df.to_csv(buf, index=False, header=False)
    buf.seek(0)
    cur.copy_expert(f"copy {table} from stdin with (format csv)", buf)
    cur.execute(f"select count(*) from {table}")
    print(f"{table}: {cur.fetchone()[0]} rows, columns: {list(df.columns)}")


def main():
    conn = psycopg2.connect(
        host=os.environ.get("PGHOST", "34.58.3.168"),
        dbname="hotzone",
        user="postgres",
        password=os.environ["PGPASSWORD"],
        connect_timeout=15,
    )
    with conn, conn.cursor() as cur:
        for table, path in FILES.items():
            load(cur, table, path)
    conn.close()


if __name__ == "__main__":
    main()
