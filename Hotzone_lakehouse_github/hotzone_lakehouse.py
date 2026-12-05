# Databricks notebook source
"""Build HotZone managed Delta tables and export an hourly Gold snapshot."""

from datetime import date
from uuid import uuid4

from pyspark.sql import functions as F

GOLD_COLUMNS = (
    "pickup_date", "pickup_hour", "pickup_location_id", "provider_id",
    "trips", "avg_fare", "avg_tip", "avg_distance",
)


def months_between(start, end):
    month = start.replace(day=1)
    while month < end:
        yield month.strftime("%Y-%m")
        month = date(month.year + (month.month == 12), month.month % 12 + 1, 1)


def identifier(value):
    if not value or not value.isascii() or not value.replace("_", "a").isalnum():
        raise ValueError("Catalog and schema must contain only letters, digits and underscores.")
    return f"`{value}`"


def read_bronze(spark, root, service, months):
    folder = f"{root.rstrip('/')}/{service}"
    available = {entry.name for entry in dbutils.fs.ls(folder)}
    paths = []
    for month in months:
        original = f"{service}_tripdata_{month}.parquet"
        prefixed = f"bronze_{service}_{original}"
        if original in available:
            paths.append(f"{folder}/{original}")
        elif prefixed in available:
            paths.append(f"{folder}/{prefixed}")
        else:
            raise FileNotFoundError(f"Missing {service} data for {month} in {folder}")

    raw = spark.read.option("mergeSchema", "true").parquet(*paths)
    return raw.withColumn("source_file", F.col("_metadata.file_name"))


def save_delta(frame, name):
    frame.write.format("delta").mode("overwrite").option("overwriteSchema", "true").saveAsTable(name)


def standardize(raw, service):
    if service == "yellow":
        pickup, dropoff = "tpep_pickup_datetime", "tpep_dropoff_datetime"
        distance, fare, tip = "trip_distance", "fare_amount", "tip_amount"
        provider = F.lit(1)
    else:
        pickup, dropoff = "pickup_datetime", "dropoff_datetime"
        distance, fare, tip = "trip_miles", "base_passenger_fare", "tips"
        provider = (
            F.when(F.col("hvfhs_license_num") == "HV0003", 2)
            .when(F.col("hvfhs_license_num") == "HV0005", 3)
        )

    # Deduplicate exact raw records before projecting shared columns. Different
    # original trips may have identical values in the shared projection.
    return raw.dropDuplicates().select(
        provider.alias("provider_id"),
        F.expr("try_cast(PULocationID AS INT)").alias("pickup_location_id"),
        F.expr("try_cast(DOLocationID AS INT)").alias("dropoff_location_id"),
        F.expr(f"try_cast({pickup} AS TIMESTAMP_NTZ)").alias("pickup_at"),
        F.expr(f"try_cast({dropoff} AS TIMESTAMP_NTZ)").alias("dropoff_at"),
        F.expr(f"try_cast({distance} AS DECIMAL(18,6))").alias("trip_distance"),
        F.expr(f"try_cast({fare} AS DECIMAL(18,6))").alias("fare_amount"),
        F.expr(f"try_cast({tip} AS DECIMAL(18,6))").alias("tip_amount"),
        "source_file",
    )


def clean_trips(trips, zones, start, end):
    pickups = zones.select(F.col("location_id").alias("pickup_location_id"))
    dropoffs = zones.select(F.col("location_id").alias("dropoff_location_id"))
    return (
        trips.withColumn("pickup_date", F.to_date("pickup_at"))
        .where(
            (F.col("pickup_date") >= F.lit(start))
            & (F.col("pickup_date") < F.lit(end))
            & (F.date_format("pickup_date", "yyyy-MM")
               == F.regexp_extract("source_file", r"([0-9]{4}-[0-9]{2})\.parquet$", 1))
            & F.col("provider_id").isNotNull()
            & (F.col("trip_distance") > 0)
            & (F.col("fare_amount") >= 0)
            & (F.col("dropoff_at") >= F.col("pickup_at"))
        )
        .join(pickups, "pickup_location_id", "left_semi")
        .join(dropoffs, "dropoff_location_id", "left_semi")
        .withColumn("pickup_hour", F.hour("pickup_at"))
    )


def aggregate_hourly(silver):
    keys = GOLD_COLUMNS[:4]
    return (
        silver.groupBy(*keys)
        .agg(
            F.count("*").alias("trips"),
            F.avg("fare_amount").cast("decimal(20,4)").alias("avg_fare"),
            F.avg("tip_amount").cast("decimal(20,4)").alias("avg_tip"),
            F.avg("trip_distance").cast("decimal(20,4)").alias("avg_distance"),
        )
        .select(*GOLD_COLUMNS)
    )


def run(spark, root, catalog, schema, start, end, export_dir):
    root = root.rstrip("/")
    export_dir = export_dir.rstrip("/")
    if not root.startswith(("gs://", "/Volumes/")):
        raise ValueError("raw_root must be a gs:// path or /Volumes/ path.")
    if not export_dir.startswith("/Volumes/"):
        raise ValueError("export_dir must be a Unity Catalog Volume path.")
    if export_dir == root or export_dir.startswith(root + "/") or root.startswith(export_dir + "/"):
        raise ValueError("The export directory and raw input directory must not overlap.")
    if end <= start:
        raise ValueError("end_date must be later than start_date.")

    # TLC Parquet timestamps represent NYC wall-clock pickup/dropoff values.
    # Use UTC in Spark to preserve their clock fields when a source is read as
    # TIMESTAMP_LTZ, then explicitly use TIMESTAMP_NTZ in the common schema.
    spark.conf.set("spark.sql.session.timeZone", "UTC")
    namespace = f"{identifier(catalog)}.{identifier(schema)}"
    spark.sql(f"CREATE SCHEMA IF NOT EXISTS {namespace}")

    months = list(months_between(start, end))
    zone_source = spark.read.option("header", True).csv(f"{root}/zones/taxi_zone_lookup.csv")
    zones = zone_source.select(F.expr("try_cast(LocationID AS INT)").alias("location_id"))
    if zones.where(F.col("location_id").isNull()).limit(1).count() or not zones.limit(1).count():
        raise ValueError("Taxi zone lookup is empty or contains invalid location IDs.")
    save_delta(zone_source, f"{namespace}.bronze_taxi_zone_lookup")

    standardized = []
    for service in ("yellow", "fhvhv"):
        name = f"{namespace}.bronze_{service}_trips"
        save_delta(read_bronze(spark, root, service, months), name)
        standardized.append(standardize(spark.table(name), service))

    silver_name = f"{namespace}.silver_trips"
    clean = clean_trips(standardized[0].unionByName(standardized[1]), zones, start, end)
    save_delta(clean, silver_name)

    silver = spark.table(silver_name)
    silver_count = silver.count()
    if silver_count == 0:
        raise ValueError("No trips passed validation for the requested dates.")

    gold_name = f"{namespace}.gold_zone_hourly_demand"
    save_delta(aggregate_hourly(silver), gold_name)
    gold = spark.table(gold_name).select(*GOLD_COLUMNS)
    counts = gold.agg(F.count("*").alias("rows"), F.sum("trips").alias("trips")).first()
    if counts.trips != silver_count:
        raise RuntimeError("Gold trip total differs from the Silver row count.")

    # Use a fresh path so overwrite mode never targets an earlier export.
    export_path = f"{export_dir}-{uuid4().hex}"
    gold.write.mode("overwrite").option("header", True).csv(export_path)
    print(f"Dates: [{start}, {end}); Gold rows: {counts.rows}; trips: {counts.trips}")
    print(f"Exported {gold_name} to {export_path}")


# COMMAND ----------

if "dbutils" in globals():
    dbutils.widgets.text("raw_root", "")
    dbutils.widgets.text("catalog", "")
    dbutils.widgets.text("schema", "hotzone")
    dbutils.widgets.text("start_date", "2026-04-01")
    dbutils.widgets.text("end_date", "2026-10-01")
    dbutils.widgets.text("export_dir", "")
    run(
        spark,
        dbutils.widgets.get("raw_root"),
        dbutils.widgets.get("catalog"),
        dbutils.widgets.get("schema"),
        date.fromisoformat(dbutils.widgets.get("start_date")),
        date.fromisoformat(dbutils.widgets.get("end_date")),
        dbutils.widgets.get("export_dir"),
    )
