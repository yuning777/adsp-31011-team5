"""Load a validated Databricks Gold CSV export into Cloud SQL PostgreSQL."""

import argparse
import csv
from datetime import date
from pathlib import Path

import psycopg2

TABLE = "public.gold_zone_hourly_demand"
COLUMNS = (
    "pickup_date", "pickup_hour", "pickup_location_id", "provider_id",
    "trips", "avg_fare", "avg_tip", "avg_distance",
)
DDL = f"""
CREATE TABLE IF NOT EXISTS {TABLE} (
    pickup_date DATE NOT NULL,
    pickup_hour SMALLINT NOT NULL CHECK (pickup_hour BETWEEN 0 AND 23),
    pickup_location_id INTEGER NOT NULL,
    provider_id SMALLINT NOT NULL CHECK (provider_id IN (1, 2, 3)),
    trips BIGINT NOT NULL CHECK (trips > 0),
    avg_fare NUMERIC(20,4) NOT NULL CHECK (avg_fare >= 0),
    avg_tip NUMERIC(20,4),
    avg_distance NUMERIC(20,4) NOT NULL CHECK (avg_distance >= 0),
    pickup_borough VARCHAR(50),
    pickup_zone_name VARCHAR(100),
    PRIMARY KEY (pickup_date, pickup_hour, pickup_location_id, provider_id)
)
"""

ALTERS = f"""
ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS pickup_borough VARCHAR(50);
ALTER TABLE {TABLE} ADD COLUMN IF NOT EXISTS pickup_zone_name VARCHAR(100)
"""


def load(conn, files, start, end, expected_rows, expected_trips):
    columns = ", ".join(COLUMNS)
    with conn, conn.cursor() as cur:
        cur.execute("SELECT pg_advisory_xact_lock(%s)", (31011005,))
        cur.execute(DDL)
        cur.execute(ALTERS)
        cur.execute(f"CREATE TEMP TABLE gold_stage (LIKE {TABLE} INCLUDING ALL) ON COMMIT DROP")
        for path in files:
            with path.open(encoding="utf-8", newline="") as stream:
                if tuple(next(csv.reader(stream), ())) != COLUMNS:
                    raise ValueError(f"Unexpected Gold CSV header in {path.name}.")
                stream.seek(0)
                cur.copy_expert(
                    f"COPY gold_stage ({columns}) FROM STDIN WITH (FORMAT CSV, HEADER TRUE)",
                    stream,
                )
        cur.execute("SELECT count(*), sum(trips), min(pickup_date), max(pickup_date) FROM gold_stage")
        rows, trips, minimum, maximum = cur.fetchone()
        if rows != expected_rows or trips != expected_trips or not start <= minimum <= maximum < end:
            raise ValueError("Staged counts or dates do not match the Databricks export.")

        cur.execute(
            f"DELETE FROM {TABLE} WHERE pickup_date >= %s AND pickup_date < %s",
            (start, end),
        )
        staged = ", ".join(f"s.{c}" for c in COLUMNS)
        cur.execute(
            f"INSERT INTO {TABLE} ({columns}, pickup_borough, pickup_zone_name) "
            f"SELECT {staged}, z.borough, z.zone_name FROM gold_stage s "
            "LEFT JOIN public.taxi_zone z ON z.location_id = s.pickup_location_id"
        )
    print(f"Loaded {rows:,} Gold rows covering {trips:,} trips into {TABLE}.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("csv_directory", type=Path)
    parser.add_argument("--start-date", required=True, type=date.fromisoformat)
    parser.add_argument("--end-date", required=True, type=date.fromisoformat)
    parser.add_argument("--expected-rows", required=True, type=int)
    parser.add_argument("--expected-trips", required=True, type=int)
    args = parser.parse_args()
    files = sorted(args.csv_directory.glob("part-*.csv"))
    if not files:
        parser.error("The export directory must contain the Databricks part-*.csv files.")
    if args.start_date >= args.end_date or min(args.expected_rows, args.expected_trips) < 1:
        parser.error("Provide a nonempty date range and positive expected counts.")

    conn = psycopg2.connect(dbname="hotzone", connect_timeout=15)
    try:
        load(conn, files, args.start_date, args.end_date, args.expected_rows, args.expected_trips)
    finally:
        conn.close()


if __name__ == "__main__":
    main()
