# Ride-Sharing Data Engineering Pipeline

A planned Python and PostgreSQL data pipeline that integrates ride-sharing source data, retains raw records, applies data quality rules, and delivers a dimensional warehouse for business analytics.

**Project status:** Design completed; implementation and verification pending. This repository is being developed as a hands-on portfolio project using simulated data. The architecture and metrics described below are design targets, not measured production results.

## Business objectives

- Track daily and monthly completed-ride fare revenue.
- Compare completed and cancelled ride counts.
- Analyze average ride distance and duration by vehicle type.
- Evaluate driver performance based on completed rides.
- Monitor payment success and failure rates by payment method.
- Compare completed-ride fare revenue by driver's city and vehicle type.

Daily analytical reports are the requirement. The proposed pipeline runs every four hours to keep data fresh during the day; no real-time tracking or streaming infrastructure is required.

## Architecture

![Proposed ride-sharing pipeline architecture](docs/diagrams/pipeline_architecture.png)

The design uses incremental batch processing with raw-first (ELT-style) ingestion. Raw records are loaded into PostgreSQL staging before transformation. SQL performs in-database transformations; Python and Pandas support extraction and transformations when needed. The combined architecture is therefore hybrid rather than exclusively SQL-based ELT.

| Database | Schema | Responsibility |
| --- | --- | --- |
| `rideshare_db` | `staging` | Preserve raw input and source metadata for replay and investigation |
| `rideshare_db` | `core` | Store accepted, normalized customers, drivers, rides and payments |
| `rideshare_db` | `audit` | Track run outcomes, rejected records and incremental watermarks |
| `rideshare_analytics_db` | `warehouse` | Store fact and dimension tables for analytics |

Python transfers accepted data between the databases. Warehouse dimensions are loaded before facts so that each fact can resolve its dimension keys. The two PostgreSQL databases do not have cross-database foreign keys.

## Data sources

All sources are planned simulations; no customer or payment credentials are required.

| Dataset | Format | Extraction approach | Business identifier |
| --- | --- | --- | --- |
| Customers | CSV | Pandas chunked CSV reader | `customer_id` |
| Drivers | JSON | Python JSON parser | `driver_id` |
| Rides | JSON | JSON parser; bounded reads if needed | `ride_id` |
| Payments | REST API | Python requests; pagination and retry handling as supported by the simulated API | `payment_id` |

Source contracts will be finalized during implementation. Each changeable source must expose a reliable update timestamp (or equivalent change cursor) and stable record identifiers. For snapshot files, incremental filtering may still require reading the snapshot; that is different from reading only changed files. The API endpoint and schema are not implemented yet.

## Incremental loading and data quality

1. Perform an initial full load as the baseline.
2. On later runs, identify new or modified records since the previous confirmed watermark.
3. Use manageable chunks if needed to limit memory usage. Choose the chunk size based on the workload rather than assuming a universal optimum.
4. Retain raw input; profile, clean and validate it. Route rejected records to audit with reasons.
5. Load accepted records into normalized core tables. Transfer data to the analytics database, resolve surrogate keys, and use idempotent UPSERT logic.
6. Record source-to-target reconciliation and advance persistent watermarks only after the required writes and durable rejection accounting succeed. If a run fails, retry from the last reliable position; a committed target load must be replay-safe.

A timestamp-plus-identifier cursor is proposed for deterministic ordering when multiple records share an update timestamp. This relies on reliable source change tracking. Late changes and source deletions require an explicit handling policy; they are not assumed to be captured by a simple timestamp filter.

Planned quality rules include required identifiers, duplicate handling, standardized status values, non-negative monetary amounts and distances, valid timestamps, and referential integrity across customers, drivers, rides and payments. Exact rule domains, rejection handling and test fixtures will be defined in the implementation phase.

## Analytical data model

![Proposed dimensional model](docs/diagrams/dimensional_model.png)

The warehouse uses a fact constellation with two fact tables and five dimensions. Date and customer are shared dimensions.

| Fact table | Grain | Measures |
| --- | --- | --- |
| `fact_rides` | One row per individual ride, including cancelled rides | Fare amount, distance in km, duration in minutes, ride count |
| `fact_payments` | One row per individual payment attempt | Payment amount, attempt count, successful and failed counts and amounts |

| Dimension | Key | Purpose |
| --- | --- | --- |
| `dim_date` | `date_key` | Calendar grouping |
| `dim_customer` | `customer_key` | Customer attributes |
| `dim_driver` | `driver_key` | Driver city, vehicle type and identity |
| `dim_ride_status` | `ride_status_key` | Ride-status filtering |
| `dim_payment_details` | `payment_details_key` | Payment method and status combinations |

The fact-to-dimension links are one-to-many from dimension to fact. Rides and payment attempts are not directly joined as fact tables for aggregate reports; joining at mismatched grains could double-count revenue. A source `ride_id` is retained in payment facts for traceability. Current-state customer and driver dimensions (SCD Type 1) are proposed for the initial build; historical attribute versioning is out of scope until explicitly required.

See [editable architecture and model](docs/diagrams/rideshare_pipeline.drawio) for both diagram pages.

### Business metric definitions

| Metric | Definition |
| --- | --- |
| Ride revenue | Sum of fare amounts for completed rides, based on ride date |
| Completed/cancelled rides | Count of rides in the respective status |
| Average ride distance or duration | Average across completed rides with valid measures |
| Driver performance | Completed ride count, fare revenue and average duration grouped by driver |
| Payment success/failure rate | Count of matching payment attempts divided by all payment attempts, multiplied by 100; avoid division by zero |
| Successful collections | Sum of amounts for successful payment attempts, using payment date for time analysis |

Ride fare revenue and collected payment amounts are different metrics. Driver city means the driver's stored city, not necessarily the pickup or drop-off city.

## Technology stack

- Python, Pandas and requests for extraction and transformation.
- PostgreSQL and SQL for staging, normalized storage, dimensional modelling and analytics.
- pytest for automated tests.
- Git and GitHub for version control.
- diagrams.net for architecture documentation.

## Proposed repository structure

```text
rideshare-data-pipeline/
├── README.md
├── docs/
│   └── diagrams/
│       ├── rideshare_pipeline.drawio
│       ├── pipeline_architecture.png
│       └── dimensional_model.png
├── data/
│   └── raw/                 # future simulated inputs (large files ignored)
├── src/
│   ├── extraction/         # planned
│   ├── transformation/     # planned
│   └── loading/            # planned
├── sql/                    # planned schemas and analytics
└── tests/                  # planned automated tests
```

Only the design files are provided at this stage. Runtime instructions, dependency files, environment configuration and sample data will be added once the corresponding implementation is available. Database credentials must be kept outside version control.

## Delivery roadmap

| Milestone | Planned work | Status |
| --- | --- | --- |
| Project design | Requirements, data flow, fact grains, dimension relationships and architecture diagrams | Complete |
| Reliable ingestion | Extract an API or large CSV; implement error handling, logging and retries | Pending |
| Transformation | Write five transformations covering cleaning, data types and derived columns; add unit tests | Pending |
| Warehouse loading | Load the star/constellation schema; implement UPSERT and verify replay without duplicates | Pending |

## Planned verification

- Compare extracted, accepted and rejected record counts.
- Test malformed input, duplicates, missing identifiers and invalid business values.
- Confirm each accepted ride and payment attempt has one fact row at its declared grain.
- Verify dimension key resolution and compare reporting totals with accepted source data.
- Run the same incremental input twice and confirm replay does not duplicate target records.
- Verify a failed load does not advance the extraction watermark prematurely.

No test pass counts, throughput measurements or data volumes are claimed until implementation has been executed and verified.

## Author

Manan Modi — Data Engineering portfolio project.
