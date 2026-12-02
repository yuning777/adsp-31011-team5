import os
import glob
import pandas as pd

DATA_DIR = "data"
OUT_DIR = "reports"

CONFIG = {
    "yellow": {
        "pu": "tpep_pickup_datetime", "do": "tpep_dropoff_datetime",
        "dist": "trip_distance", "fare": "fare_amount",
    },
    "fhvhv": {
        "pu": "pickup_datetime", "do": "dropoff_datetime",
        "dist": "trip_miles", "fare": "base_passenger_fare",
    },
}


def pct(mask, n):
    return round(mask.sum() / n * 100, 2)


def profile_file(path, service, cfg, zone_ids):
    month = os.path.basename(path).split("_")[-1].replace(".parquet", "")
    df = pd.read_parquet(path)
    n = len(df)

    pu, do = df[cfg["pu"]], df[cfg["do"]]
    start = pd.Timestamp(f"{month}-01")
    end = start + pd.offsets.MonthBegin(1)

    key = [cfg["pu"], cfg["do"], "PULocationID", "DOLocationID", cfg["dist"], cfg["fare"]]
    missing = df[key].isna().any(axis=1)
    bad_dist = df[cfg["dist"]] <= 0
    bad_fare = df[cfg["fare"]] < 0
    bad_time = do < pu
    out_of_month = (pu < start) | (pu >= end)
    bad_zone = ~df["PULocationID"].isin(zone_ids) | ~df["DOLocationID"].isin(zone_ids)
    unknown_zone = df["PULocationID"].isin([264, 265]) | df["DOLocationID"].isin([264, 265])
    dup = df.duplicated()
    kept = ~(missing | bad_dist | bad_fare | bad_time | out_of_month | bad_zone | dup)

    summary = {
        "service": service,
        "month": month,
        "size_mb": round(os.path.getsize(path) / 1e6, 1),
        "rows": n,
        "columns": df.shape[1],
        "min_pickup": pu.min(),
        "max_pickup": pu.max(),
        "missing_pct": pct(missing, n),
        "distance_le_0_pct": pct(bad_dist, n),
        "negative_fare_pct": pct(bad_fare, n),
        "dropoff_before_pickup_pct": pct(bad_time, n),
        "pickup_outside_month_pct": pct(out_of_month, n),
        "zone_not_in_lookup_pct": pct(bad_zone, n),
        "unknown_zone_pct": pct(unknown_zone, n),
        "duplicate_pct": pct(dup, n),
        "kept_pct": pct(kept, n),
    }

    nulls = df.isna().sum().reset_index()
    nulls.columns = ["column", "null_count"]
    nulls["null_pct"] = (nulls["null_count"] / n * 100).round(2)
    nulls.insert(0, "month", month)
    nulls.insert(0, "service", service)

    return summary, nulls


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    zones = pd.read_csv(os.path.join(DATA_DIR, "taxi_zone_lookup.csv"))
    zone_ids = set(zones["LocationID"])

    summaries, null_tables = [], []
    for service, cfg in CONFIG.items():
        for path in sorted(glob.glob(os.path.join(DATA_DIR, f"{service}_tripdata_*.parquet"))):
            print("profiling", os.path.basename(path))
            s, nl = profile_file(path, service, cfg, zone_ids)
            summaries.append(s)
            null_tables.append(nl)

    summary = pd.DataFrame(summaries)
    nulls = pd.concat(null_tables, ignore_index=True)

    summary.to_csv(os.path.join(OUT_DIR, "profiling_summary.csv"), index=False)
    nulls.to_csv(os.path.join(OUT_DIR, "null_counts.csv"), index=False)

    print("\nzone lookup:", len(zones), "rows,", zones.shape[1], "columns")
    print(summary.drop(columns=["min_pickup", "max_pickup"]).to_string(index=False))


if __name__ == "__main__":
    main()