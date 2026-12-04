import io
import os
import sys
import pandas as pd
import psycopg2

DATA_DIR = "data"
DAY = sys.argv[1] if len(sys.argv) > 1 else "2026-09-15"
START = pd.Timestamp(DAY)
END = START + pd.Timedelta(days=1)
MONTH = DAY[:7]

TRIP_COLS = [
    "trip_id", "provider_id", "pickup_location_id", "dropoff_location_id",
    "pickup_at", "dropoff_at", "trip_distance", "fare_amount", "tip_amount",
    "tolls_amount", "congestion_surcharge", "airport_fee", "cbd_congestion_fee",
    "source_file",
]


def connect():
    return psycopg2.connect(
        host=os.environ.get("PGHOST", "34.58.3.168"),
        port=5432,
        dbname="hotzone",
        user="postgres",
        password=os.environ["PGPASSWORD"],
    )


def copy_df(cur, df, table, cols):
    buf = io.StringIO()
    df[cols].to_csv(buf, index=False, header=False)
    buf.seek(0)
    cur.copy_expert(f"copy {table} ({', '.join(cols)}) from stdin with (format csv)", buf)


def clean(df, zone_ids):
    key = ["pickup_at", "dropoff_at", "pickup_location_id", "dropoff_location_id",
           "trip_distance", "fare_amount"]
    ok = (
        df[key].notna().all(axis=1)
        & (df["pickup_at"] >= START) & (df["pickup_at"] < END)
        & (df["trip_distance"] > 0)
        & (df["fare_amount"] >= 0)
        & (df["dropoff_at"] >= df["pickup_at"])
        & df["pickup_location_id"].isin(zone_ids)
        & df["dropoff_location_id"].isin(zone_ids)
    )
    return df[ok].copy()


def load_zones(cur):
    cur.execute("select count(*) from taxi_zone")
    if cur.fetchone()[0] > 0:
        return
    z = pd.read_csv(os.path.join(DATA_DIR, "taxi_zone_lookup.csv"))
    z.columns = ["location_id", "borough", "zone_name", "service_zone"]
    copy_df(cur, z, "taxi_zone", list(z.columns))
    print("loaded taxi_zone:", len(z))


def load_yellow(cur, next_id, zone_ids):
    name = f"yellow_tripdata_{MONTH}.parquet"
    df = pd.read_parquet(
        os.path.join(DATA_DIR, name),
        filters=[("tpep_pickup_datetime", ">=", START), ("tpep_pickup_datetime", "<", END)],
    )
    df = df.rename(columns={
        "tpep_pickup_datetime": "pickup_at", "tpep_dropoff_datetime": "dropoff_at",
        "PULocationID": "pickup_location_id", "DOLocationID": "dropoff_location_id",
        "Airport_fee": "airport_fee", "payment_type": "payment_type_id",
        "RatecodeID": "rate_code_id",
    })
    df = clean(df, zone_ids)

    for c in ["payment_type_id", "rate_code_id", "passenger_count"]:
        df[c] = df[c].astype("Int64")
    df.loc[~df["payment_type_id"].isin(range(0, 7)), "payment_type_id"] = pd.NA
    df.loc[~df["rate_code_id"].isin([1, 2, 3, 4, 5, 6, 99]), "rate_code_id"] = pd.NA

    df["provider_id"] = 1
    df["source_file"] = name
    df["trip_id"] = range(next_id, next_id + len(df))

    copy_df(cur, df, "trip", TRIP_COLS)
    copy_df(cur, df, "yellow_trip",
            ["trip_id", "payment_type_id", "rate_code_id", "passenger_count", "total_amount"])
    print("loaded yellow trips:", len(df))
    return next_id + len(df)


def load_fhvhv(cur, next_id, zone_ids):
    name = f"fhvhv_tripdata_{MONTH}.parquet"
    cols = [
        "hvfhs_license_num", "pickup_datetime", "dropoff_datetime",
        "PULocationID", "DOLocationID", "trip_miles", "base_passenger_fare",
        "tips", "tolls", "congestion_surcharge", "airport_fee", "cbd_congestion_fee",
        "request_datetime", "on_scene_datetime", "driver_pay",
        "shared_request_flag", "wav_request_flag",
    ]
    df = pd.read_parquet(
        os.path.join(DATA_DIR, name), columns=cols,
        filters=[("pickup_datetime", ">=", START), ("pickup_datetime", "<", END)],
    )
    df = df.rename(columns={
        "pickup_datetime": "pickup_at", "dropoff_datetime": "dropoff_at",
        "PULocationID": "pickup_location_id", "DOLocationID": "dropoff_location_id",
        "trip_miles": "trip_distance", "base_passenger_fare": "fare_amount",
        "tips": "tip_amount", "tolls": "tolls_amount",
        "request_datetime": "request_at", "on_scene_datetime": "on_scene_at",
    })
    df["provider_id"] = df["hvfhs_license_num"].map({"HV0003": 2, "HV0005": 3})
    df = df[df["provider_id"].notna()]
    df = clean(df, zone_ids)

    df["provider_id"] = df["provider_id"].astype(int)
    df["source_file"] = name
    df["trip_id"] = range(next_id, next_id + len(df))

    copy_df(cur, df, "trip", TRIP_COLS)
    copy_df(cur, df, "hvfhv_trip",
            ["trip_id", "request_at", "on_scene_at", "driver_pay",
             "shared_request_flag", "wav_request_flag"])
    print("loaded hvfhv trips:", len(df))
    return next_id + len(df)


def main():
    print("loading trips for", DAY)
    conn = connect()
    with conn, conn.cursor() as cur:
        load_zones(cur)
        cur.execute("select location_id from taxi_zone")
        zone_ids = {r[0] for r in cur.fetchall()}

        cur.execute("delete from trip where pickup_at >= %s and pickup_at < %s", (START, END))
        cur.execute("select coalesce(max(trip_id), 0) + 1 from trip")
        next_id = cur.fetchone()[0]

        next_id = load_yellow(cur, next_id, zone_ids)
        next_id = load_fhvhv(cur, next_id, zone_ids)

        cur.execute("select setval(pg_get_serial_sequence('trip', 'trip_id'), "
                    "(select max(trip_id) from trip))")

        for t in ["taxi_zone", "trip", "yellow_trip", "hvfhv_trip"]:
            cur.execute(f"select count(*) from {t}")
            print(t, cur.fetchone()[0])
    conn.close()


if __name__ == "__main__":
    main()