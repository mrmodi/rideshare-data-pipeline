# Ride-sharing data pipeline

This project combines customer, driver, ride and payment records in a PostgreSQL warehouse and publishes seven analytics tables to BigQuery through Parquet and Google Cloud Storage. It answers questions about ride completion, customer spending and payment reliability.

**491,084 ride requests** · **429,086 payment attempts** · **90.96% ride completion** · **97.00% payment success**

[Architecture](#architecture) · [Warehouse model](#warehouse-model) · [Data quality](#data-quality) · [Analysis](#analysis) · [Local setup](#local-setup)

## Architecture

![Ride-sharing pipeline from CSV, JSON and REST API sources through PostgreSQL, Parquet and Cloud Storage to BigQuery](docs/diagrams/rideshare_architecture.png)

[Editable architecture diagram](docs/diagrams/rideshare_architecture.drawio) · [Open diagrams.net](https://app.diagrams.net/)

| Stage | Implementation |
| --- | --- |
| Extract | Python reads customer CSV files, driver and ride JSON files, and payment records from a REST API. |
| Validate and transform | PostgreSQL staging tables hold source records. Validation separates accepted records from rejections. Core tables hold accepted data, and audit records support troubleshooting. |
| Model | The local analytics warehouse organizes the data into five dimensions and two fact tables. |
| Export | Python and PyArrow write one Parquet file per table. DuckDB supports local SQL checks on the exported data. |
| Load | The seven files were uploaded to Cloud Storage and loaded into native BigQuery tables in the same region, `us-central1`. |
| Analyze | BigQuery SQL combines facts and dimensions to calculate ride, customer, driver and payment metrics. |

The cloud upload and table loads for this snapshot were performed through the Google Cloud console.

## Warehouse model

Each fact table describes a different event. A ride request and a payment attempt have separate identifiers and dates. Joining both facts on `ride_id` can repeat a ride's fare when there are multiple attempts. For ride-level reporting, aggregate the payments by ride before joining.

| BigQuery table | What one row represents | Rows |
| --- | --- | ---: |
| `fact_rides` | One ride request, identified by `ride_id` | 491,084 |
| `fact_payments` | One payment attempt, identified by `payment_id` | 429,086 |
| `dim_customer` | One customer | 49,000 |
| `dim_driver` | One driver | 10,000 |
| `dim_date` | One calendar date | 1,096 |
| `dim_payment_details` | One payment method and status combination | 8 |
| `dim_ride_status` | One ride status | 2 |
| **Total** | **Across all seven tables** | **980,276** |

Both facts use `customer_key` and `date_key`. Rides also reference the driver and ride status dimensions. Payments reference the payment details dimension and retain the associated `ride_id`.

## Data quality

| Check | Result for the published dataset |
| --- | --- |
| Compare local Parquet row counts with BigQuery | All seven counts matched |
| Check each table's identifying key | Zero null keys and zero duplicate keys |
| Check eight relationships across facts and dimensions | Zero missing or unmatched references |
| Compare converted dates with the corresponding date keys | All 491,084 rides and 429,086 payment attempts matched |
| Compare each corrected fact table with its converted source rows | Zero mismatched records |

### Handling Parquet timestamps

The Parquet files encoded `requested_at` and `paid_at` as nanosecond timestamps with `isAdjustedToUTC=false`. BigQuery loaded both as integers. The warehouse uses `DATETIME` to preserve the original calendar and clock values without assigning a business time zone.

Before conversion, both columns were checked for values with a nonzero remainder after division by 1,000. There were none, so conversion to microseconds preserved the available precision. The following expression shows the conversion for payments.

```sql
DATETIME(TIMESTAMP_MICROS(DIV(paid_at, 1000)), 'UTC')
```

UTC here is a decoding convention. The source does not establish the local time zone of a ride. The original Parquet files are unchanged, so the schema and precision checks should be repeated on future loads.

## Analysis

The snapshot covers ride requests from 1 January 2025 through 30 November 2026. Payments extend into 1 December 2026. December contains only 20 successful payments and is excluded from full-month comparisons.

| Business question | Result |
| --- | --- |
| How many rides were completed? | 446,697 of 491,084 requests (90.96%) |
| Who cancelled rides? | Customers cancelled 22,317 rides and drivers cancelled 22,070 |
| How much was collected? | ₹11,49,43,459.81 across 416,207 successful payments |
| What was the average successful payment? | ₹276.17 |
| Which complete month had the highest collections? | March 2026, with ₹51,90,269.29 across 18,799 successful payments |
| How many payment attempts failed? | 12,879 of 429,086 attempts (3.00%) |

Successful payments measure collections. Ride fares measure charges. Failed attempts totalled ₹35,55,727.75, but retries could recover some of that amount.

### Payment reliability by method

| Method | Attempts | Successful | Failed | Failure rate |
| --- | ---: | ---: | ---: | ---: |
| Card | 106,959 | 103,680 | 3,279 | 3.07% |
| Cash | 107,004 | 103,754 | 3,250 | 3.04% |
| UPI | 107,907 | 104,702 | 3,205 | 2.97% |
| Wallet | 107,216 | 104,071 | 3,145 | 2.93% |

Card and Wallet differed by just 0.14 percentage points. These totals describe payment outcomes and do not establish why a payment failed.

### Reproduce the payment report

Run this GoogleSQL query in the project containing the `rideshare_warehouse` dataset. The denominator includes all attempts for each payment method.

```sql
SELECT
    p.payment_method,
    SUM(f.payment_attempt_count) AS attempts,
    SUM(f.successful_payment_count) AS successful,
    SUM(f.failed_payment_count) AS failed,
    ROUND(100 * SAFE_DIVIDE(
        SUM(f.failed_payment_count), SUM(f.payment_attempt_count)
    ), 2) AS failure_rate_pct
FROM `rideshare_warehouse.fact_payments` AS f
JOIN `rideshare_warehouse.dim_payment_details` AS p
    ON f.payment_details_key = p.payment_details_key
GROUP BY p.payment_method
ORDER BY failure_rate_pct DESC, p.payment_method;
```

## Local setup

The project was developed using Python 3.10, PostgreSQL 17 in Docker, Docker Compose and Windows PowerShell. Run the commands below from the repository root.

### 1. Install Python dependencies

```powershell
python -m venv .venv
.\\.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
python -m pip check
```

### 2. Configure local services

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Fill in local database and pgAdmin credentials in `.env`. Keep credentials and private source data out of version control.

```powershell
docker compose config --quiet
docker compose up -d postgres pgadmin
docker compose ps
```

The Compose setup exposes PostgreSQL at `127.0.0.1:5433` and [pgAdmin](http://127.0.0.1:5050) on port 5050. Containers on the Compose network connect to `postgres:5432`.

### 3. Export and verify a populated warehouse

Starting the containers creates the local services. The export requires the source data to have been ingested, validated and loaded into the PostgreSQL analytics warehouse. Check the database settings in `src/config/settings.py` before running the export from the host.

```powershell
python -m scripts.export_parquet
python -m scripts.verify_parquet
```

The expected output in `data/parquet/` is five `dim_*.parquet` files and two `fact_*.parquet` files. Exclude the practice file `sample_rides.parquet` from the warehouse load.

### 4. Load the cloud warehouse

1. Upload the seven warehouse files to the `parquet/` folder in a private Cloud Storage bucket.
2. Create the BigQuery dataset `rideshare_warehouse` in the bucket's region.
3. Load each Parquet file into a separate native table. Use the filename without its extension as the final table name.
4. Inspect both fact schemas. If either time column arrives as an integer, validate and convert it in a staging table before publishing the final table.
5. Reconcile counts and keys against the source files, then run the payment report above.

The figures in this README describe the original project snapshot. For a new extract, use its own source counts as the validation baseline.
