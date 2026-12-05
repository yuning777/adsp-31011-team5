# Architecture: OLTP vs Lakehouse

HotZone uses two storage layers for two different jobs. Cloud SQL (PostgreSQL) is the
operational store. It keeps trip records in a normalized model and enforces data integrity.
Databricks (Delta Lake) is the analytical store. It processes all six months of data and
produces aggregated tables for analysis and the dashboard.

```
TLC website -> GCS bronze/ -+-> Cloud SQL (OLTP): normalized EER model, one sample day
                            |
                            +-> Databricks (Lakehouse): Bronze -> Silver -> Gold
                                                                       |
                                              gold_zone_hourly_demand -> Dashboard
```

## Comparison

| | OLTP: Cloud SQL PostgreSQL | Lakehouse: Databricks + Delta Lake |
|---|---|---|
| Purpose | Store individual trips correctly | Analyze trends across all trips |
| Data volume | One sample day (773,557 trips) | Six months (about 150 million trips) |
| Data model | 3NF EER: 7 tables, primary and foreign keys | Medallion layers; Gold is denormalized and pre-aggregated |
| Typical query | Look up one trip and its zone, provider and payment type | Count trips by zone, hour and provider over months |
| Integrity | Enforced by the database: foreign keys, NOT NULL, CHECK (dropoff after pickup) | Enforced in code during the Silver cleaning step |
| Scaling | Single small instance (db-f1-micro) | Distributed Spark compute |
| Cost | Charged while the instance runs; we stop it when not in use | Charged per compute time; clusters stop after jobs |

## Why Not Use Only One?

**Only OLTP:** PostgreSQL on a small instance cannot scan 150 million rows quickly. Every
dashboard query would need joins and full-table aggregations, which would be slow and costly.

**Only Lakehouse:** Delta tables do not enforce foreign keys. Without the OLTP model, there is
no place that guarantees every trip points to a valid zone and provider, and the EER design
would only exist on paper.

Using both lets each layer do what it is good at: the OLTP layer keeps the data correct,
and the Lakehouse makes the data fast to analyze.

## Example: Joins on taxi_zone

In the OLTP model, `trip` has two foreign keys to `taxi_zone`: `pickup_location_id` and
`dropoff_location_id`. Pickup and dropoff zones are the same entity in two roles, so we keep
one `taxi_zone` table instead of duplicating it. This avoids repeated data and follows 3NF.

The tradeoff is that a query showing both zone names must join `taxi_zone` twice. This is
acceptable in the OLTP layer, where `taxi_zone` has only 265 rows and queries touch a small
number of trips.

For analytics, the Gold table removes this cost. `gold_zone_hourly_demand` is already
aggregated by pickup zone, hour and provider, so the dashboard reads a small table instead of
millions of trips. Storing zone names directly in the Gold table removes the remaining join.

This is the main OLTP vs OLAP tradeoff in our project:

- **OLTP:** normalized, no repeated data, more joins
- **OLAP:** denormalized, some repeated data, few or no joins, faster reads

## Boundary Between the Layers

| Data | Stored in | Reason |
|---|---|---|
| Raw TLC files | GCS `bronze/` | Cheap object storage; single source for both layers |
| Individual trips with keys and constraints | Cloud SQL | Shows the EER model and enforces integrity |
| Cleaned and unified trips (all six months) | Databricks Silver | Too large for the OLTP instance |
| Zone-hour-provider demand | Databricks Gold, copied to Cloud SQL | Small enough to serve the dashboard directly |
