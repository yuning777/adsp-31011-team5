# HotZone: When and Where Do NYC Taxis Get Busy?

ADSP 31011 Cloud-Native Data Engineering, Final Project, Team 5

## Business Questions

1. Which areas and hours have the most trips?
2. How do fares and tips change by time and distance?
3. How do yellow taxis compare with Uber and Lyft?

## Data

NYC TLC Trip Record Data, April to September 2026.

| Dataset | Rows per month | Columns | Format |
|---|---|---|---|
| Yellow Taxi | about 3.3 to 3.9 million | 21 | Parquet |
| High-Volume FHV (Uber, Lyft) | about 20.5 to 22.1 million | 25 | Parquet |
| Taxi Zone Lookup | 265 rows | 4 | CSV |
| Taxi Zone Shapefile | 263 zones | | Shapefile |

In total, about 150 million trips and 3.5 GB.

## Architecture

```
NYC TLC website
   |  download_tlc.py (Docker)
   v
Google Cloud Storage: gs://adsp-31011-team5-data/bronze/
   |                                  |
   |  database/load_trips.py          |  Databricks (Hotzone_lakehouse_github/)
   v                                  v
Cloud SQL PostgreSQL (OLTP)      Bronze -> Silver -> Gold
EER model, one sample day            |
                                     v
                     gold_zone_hourly_demand in Cloud SQL
                                     |
                                     v
                                 Dashboard
```

## Repository Structure

| Path | Purpose |
|---|---|
| `download_tlc.py` | Downloads TLC files and uploads them to GCS `bronze/` |
| `Dockerfile` | Container for the ingestion script |
| `profiling/profile_tlc.py` | Data quality checks on all six months |
| `reports/` | Profiling results (`profiling_summary.csv`, `null_counts.csv`) |
| `database/schema.sql` | PostgreSQL tables based on the EER model |
| `database/seed_lookups.sql` | Lookup data for providers, payment types and rate codes |
| `database/run_sql.py` | Runs SQL files against Cloud SQL |
| `database/load_trips.py` | Cleans one day of trips and loads it into Cloud SQL |
| `Hotzone_lakehouse_github/` | Databricks Medallion pipeline and Gold table loader |
| `analysis/` | SQL business analysis for Q1–Q3 and data validation |
| `results/` | Query results exported as CSV |
| `model/` | LightGBM demand forecasting notebook, charts and outputs |
| `dashboard/` | Tableau dashboard (packaged workbook) |
| `docs/eer.png` | EER diagram |
| `docs/architecture.md` | OLTP vs Lakehouse design and tradeoffs |
| `tests/check_schema.sql` | Checks tables, foreign keys and constraints |
| `.github/workflows/ci.yml` | CI: Python syntax, PostgreSQL schema test, Docker build, SQL lint |

## Data Model (OLTP)

![EER diagram](docs/eer.png)

- `trip` stores fields shared by all trips.
- `yellow_trip` and `hvfhv_trip` store service-specific fields (1:1 specialization).
- `taxi_zone` is referenced twice by `trip`, through `pickup_location_id` and `dropoff_location_id`.
- `service_provider`, `payment_type` and `rate_code` are lookup tables.

See [docs/architecture.md](docs/architecture.md) for the OLTP vs Lakehouse tradeoffs.

## Data Quality

Results from `profiling/profile_tlc.py` on all six months:

- No missing key fields, duplicate rows, reversed timestamps or out-of-month records.
- All zone IDs match the lookup table.
- Yellow: about 3.6% to 3.8% of trips have distance of 0 or less, and about 0.4% have negative fares. About 96% of rows are kept.
- HVFHV: fewer than 0.05% of rows fail checks. About 99.97% of rows are kept.
- Zones 264 and 265 (unknown) are kept and labeled "Unknown".

Cleaning rules: remove rows with distance of 0 or less, negative fares, dropoff before pickup, or missing key fields.

## How to Reproduce

### 1. Setup

```
git clone https://github.com/yuning777/adsp-31011-team5.git
cd adsp-31011-team5
pip install -r requirements.txt
gcloud auth login
gcloud config set project adsp-31011-team5
```

### 2. Ingest data to GCS

```
python download_tlc.py
```

Or with Docker:

```
docker build -t hotzone-ingest .
docker run --rm \
  -v "$HOME/.config/gcloud:/root/.config/gcloud" \
  -v "$PWD/data:/app/data" \
  hotzone-ingest
```

### 3. Profile the data

```
python profiling/profile_tlc.py
```

### 4. Build the OLTP database

Start Cloud SQL, set the variables from `.env.example`, then:

```
gcloud sql instances patch hotzone-pg --activation-policy=ALWAYS
export PGHOST=your-cloud-sql-public-ip
export PGPASSWORD=your-postgres-password
python database/run_sql.py database/schema.sql database/seed_lookups.sql
python database/load_trips.py 2026-09-15
gcloud sql instances patch hotzone-pg --activation-policy=NEVER
```

Your IPv4 address must be added to the instance's authorized networks.

### 5. Lakehouse

See `Hotzone_lakehouse_github/README.md`.

### 6. Analysis and Dashboard

**SQL analysis** (`analysis/`, run against Cloud SQL; outputs saved in `results/`)

| File | Question |
|---|---|
| `data_validation.sql` | Coverage checks on the Gold and trip tables |
| `q1_demand_analysis.sql` | Q1: Which zones and hours have the most trips? |
| `q2_fare_tip_analysis.sql` | Q2: How do fares and tips change by time and distance? |
| `q3_provider_comparison.sql` | Q3: How do Yellow taxis compare with Uber and Lyft? |

```bash
export PGPASSWORD=...   # never commit the password
psql -h 34.58.3.168 -U postgres -d hotzone -f analysis/q1_demand_analysis.sql
```

**Demand prediction** (`model/`)

Open `model/demand_prediction.ipynb` and run all cells. It trains a LightGBM model on zone-hourly demand and compares it with baseline models. Outputs (model file, metrics, predictions) are saved in `model/outputs/`.

**Dashboard** (`dashboard/`)

The HotZone Analytics dashboard connects directly to the PostgreSQL database hosted on Google Cloud SQL, using the `demand_predictions`, `taxi_zone`, and `model_comparison` tables.

Two versions are provided:

- **Live Version:** Connects directly to Cloud SQL and requires database access.
- **Offline Version:** Uses packaged Tableau data extracts, allowing users to explore the dashboard without an active database connection.

Both versions provide the same interactive visualizations and filtering capabilities.

## CI

Every push to `main` runs:

- `python-checks`: checks all Python files for syntax errors
- `postgres-schema`: builds the schema in a temporary PostgreSQL and checks keys and constraints
- `docker-build`: builds the ingestion image

## Team

- Yuning Ren: ingestion, data profiling, EER model, Cloud SQL
- Xuzheng Gan: Databricks lakehouse
- Runlin Liu: analysis and dashboard

See `References.md` for sources.
