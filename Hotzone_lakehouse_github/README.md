# HotZone Databricks Lakehouse

Run `hotzone_lakehouse.py` as a Databricks Python notebook. It reads TLC
Parquet and the taxi-zone lookup, builds managed Delta tables, and exports
the Gold aggregates for the `hotzone` PostgreSQL database.

## Choose a workspace and prepare the input

- **Databricks on GCP** — use a Unity Catalog external location with access
  to the team's GCS Bronze prefix. Set `raw_root` to that `gs://.../bronze`
  path or the equivalent external volume path.
- **Databricks with a managed Volume** — copy the input files to a Unity
  Catalog Volume and use `/Volumes/<catalog>/<schema>/<volume>/bronze`
  for `raw_root`. The team used this path in its Trial workspace because
  direct access to the GCS bucket failed its credential check.

Expected folders match the existing GCS uploader:

```text
bronze/
  yellow/yellow_tripdata_2026-09.parquet
  fhvhv/fhvhv_tripdata_2026-09.parquet
  zones/taxi_zone_lookup.csv
```

Use the same naming pattern for April through August. The notebook also
accepts GCS download names like `bronze_fhvhv_fhvhv_tripdata_2026-04.parquet`
inside the matching service folder. If both names exist for a service and
month, the notebook reads the original filename once. The zone shapefile
is used by the dashboard.

## Build and export the Delta tables

1. Import the notebook source into Databricks. Select a catalog in which
   you can create tables and a writable managed Volume for exports.
2. For the first run, use a separate schema such as `hotzone_sample`.
   Set `start_date=2026-09-15` and `end_date=2026-09-16`. Both September
   files must be present. Bronze retains the full files, while Silver and
   Gold cover the requested pickup dates.
3. Set an output path prefix, for example
   `/Volumes/<catalog>/<schema>/<volume>/exports/hotzone-sep15`.
   The notebook adds a unique suffix and prints the resulting export
   path after the write succeeds. Keep all CSV parts from that path together.
4. Use the `hotzone` analysis schema and the default date range
   `[2026-04-01, 2026-10-01)` for the full build. Delta tables are
   snapshots of the selected inputs and are rebuilt on each run.
   Run one build at a time per target schema.

Bronze retains each source schema and the trip source filename. Silver
removes exact duplicate raw rows within each file, rejects records outside
their source month, validates required values and both zone IDs, and
standardizes pickup time, drop-off time, distance, fare and tip. The
provider IDs follow the PostgreSQL loader: 1 Yellow Taxi, 2 Uber
(`HV0003`), and 3 Lyft (`HV0005`). Unmapped providers are excluded.
Zone IDs 264 and 265 are retained when present in the lookup. Describe them
as unknown or outside NYC in dashboard labels and omit them from polygon
maps where there is no matching geometry. Trip hours follow NYC wall time.
Gold contains one row per pickup date, hour, zone and provider. The
average fare uses TLC `fare_amount` for Yellow Taxi and
`base_passenger_fare` for HVFHV. Missing tips are excluded from the
average, and a group with no reported tips has a null average.

The notebook reconciles the Gold sum of trips with the Silver row count.
Record the printed date range, Gold row count and total trips.

## Publish to Cloud SQL

Download the exported `part-*.csv` files using your team's Databricks
access. Run the loader from a machine that can reach Cloud SQL through
your team's configured connection, such as a Cloud SQL Auth Proxy.
Set standard PostgreSQL connection settings (`PGHOST`, `PGPORT`,
`PGUSER`, and `PGPASSFILE` or `PGPASSWORD`) outside Git. The loader
connects to `hotzone`.

```bash
python -m pip install psycopg2-binary
python lakehouse/load_gold_cloud_sql.py ./gold-export \
  --start-date 2026-09-15 --end-date 2026-09-16 \
  --expected-rows "$HOTZONE_GOLD_ROWS" --expected-trips "$HOTZONE_GOLD_TRIPS"
```

Set the expected counts to the notebook's printed values. The loader
stages every CSV part, checks counts and unique keys, then replaces the
requested date range in a single transaction. Reloading a range replaces
its current results. Tableau or Streamlit can query
`public.gold_zone_hourly_demand` and join `taxi_zone` on
`pickup_zone_id = location_id` and `service_provider` on `provider_id`.

## Verify the full run

The team ran the notebook in `workspace.hotzone` with the raw root
`/Volumes/workspace/hotzone_sample/files/bronze`. The expected published
result for April 1 through September 30, 2026 is **2,806,506 Gold rows**,
**147,954,081 trips**, and **183 distinct pickup dates**.

```sql
SELECT COUNT(*) AS gold_rows,
       SUM(trips) AS total_trips,
       COUNT(DISTINCT pickup_date) AS days_covered
FROM public.gold_zone_hourly_demand
WHERE pickup_date >= DATE '2026-04-01'
  AND pickup_date <  DATE '2026-10-01';
```
