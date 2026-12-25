"""Prepare and load ride-sharing warehouse fact tables."""
from decimal import Decimal

from psycopg2 import sql

from contextlib import closing
from time import perf_counter

import pandas as pd

from src.database.connection import get_connection

from src.loading.common_loading import (
    execute_batch_load,
    get_table_count
)

from src.loading.dimension_loader import (
    prepare_lookup_sources
)

from src.utils.logger import get_logger


logger = get_logger(__name__)

# ============================================================
# RIDE FACT COLUMNS
# ============================================================

RIDE_FACT_COLUMNS = [
    "ride_id",
    "date_key",
    "customer_key",
    "driver_key",
    "ride_status_key",
    "requested_at",
    "cancelled_by",
    "fare_amount",
    "ride_distance_km",
    "ride_duration_min",
    "rating",
    "ride_count"
]


# ============================================================
# PAYMENT FACT COLUMNS
# ============================================================

PAYMENT_FACT_COLUMNS = [
    "payment_id",
    "ride_id",
    "date_key",
    "customer_key",
    "payment_details_key",
    "paid_at",
    "payment_amount",
    "payment_attempt_count",
    "successful_payment_count",
    "failed_payment_count",
    "successful_payment_amount",
    "failed_payment_amount"
]

# ============================================================
# RETRIEVE A DIMENSION LOOKUP
# ============================================================

def fetch_lookup(cursor, query, columns):

    cursor.execute(query)

    records = cursor.fetchall()

    if not records:

        raise ValueError(
            "Dimension lookup returned no records"
        )

    df = pd.DataFrame(
        records,
        columns=columns
    )

    if df.isna().any().any():

        raise ValueError(
            "Dimension lookup contains missing values"
        )

    return df

# ============================================================
# LOAD ALL DIMENSION LOOKUPS
# ============================================================

def load_dimension_lookups(cursor):

    logger.info("Dimension lookup retrieval started")

    lookups = {}

    # Customer dimension

    lookups["customers"] = fetch_lookup(
        cursor,
        """
        SELECT
            customer_key,
            customer_id
        FROM warehouse.dim_customer
        """,
        [
            "customer_key",
            "customer_id"
        ]
    )

    # Driver dimension

    lookups["drivers"] = fetch_lookup(
        cursor,
        """
        SELECT
            driver_key,
            driver_id
        FROM warehouse.dim_driver
        """,
        [
            "driver_key",
            "driver_id"
        ]
    )

    # Date dimension

    lookups["dates"] = fetch_lookup(
        cursor,
        """
        SELECT
            date_key,
            full_date
        FROM warehouse.dim_date
        """,
        [
            "date_key",
            "full_date"
        ]
    )

    # Ride status dimension

    lookups["ride_status"] = fetch_lookup(
        cursor,
        """
        SELECT
            ride_status_key,
            ride_status
        FROM warehouse.dim_ride_status
        """,
        [
            "ride_status_key",
            "ride_status"
        ]
    )

    # Payment details dimension

    lookups["payment_details"] = fetch_lookup(
        cursor,
        """
        SELECT
            payment_details_key,
            payment_method,
            payment_status
        FROM warehouse.dim_payment_details
        """,
        [
            "payment_details_key",
            "payment_method",
            "payment_status"
        ]
    )

    # Convert PostgreSQL dates to Pandas datetime

    lookups["dates"]["full_date"] = pd.to_datetime(
        lookups["dates"]["full_date"]
    )

    for name, df in lookups.items():

        logger.info(
            "%s lookup retrieved | Records: %s",
            name,
            len(df)
        )

    logger.info(
        "All dimension lookups retrieved successfully"
    )

    return lookups

# ============================================================
# RESOLVE SURROGATE KEYS
# ============================================================

def resolve_surrogate_key(
    df,
    lookup_df,
    source_columns,
    lookup_columns,
    key_column,
    lookup_name
):
    """Resolve a warehouse dimension key using a left join."""

    records_before = len(df)

    if lookup_df.empty:

        raise ValueError(
            f"{lookup_name} lookup is empty"
        )

    if key_column in df.columns:

        raise ValueError(
            f"{key_column} already exists in source DataFrame"
        )

    if len(source_columns) != len(lookup_columns):

        raise ValueError(
            "Source and lookup column counts must match"
        )

    if lookup_df[lookup_columns].isna().any().any():

        raise ValueError(
            f"{lookup_name} contains missing lookup identifiers"
        )

    if lookup_df.duplicated(
        subset=lookup_columns
    ).any():

        raise ValueError(
            f"{lookup_name} contains duplicate lookup identifiers"
        )

    lookup = lookup_df[
        lookup_columns + [key_column]
    ].copy()

    result = df.merge(
        lookup,
        how="left",
        left_on=source_columns,
        right_on=lookup_columns,
        validate="many_to_one",
        sort=False
    )

    if len(result) != records_before:

        raise ValueError(
            f"{lookup_name} lookup changed the record count"
        )

    missing_keys = int(
        result[key_column].isna().sum()
    )

    if missing_keys > 0:

        raise ValueError(
            f"{lookup_name} lookup failed for "
            f"{missing_keys} records"
        )

    # Remove additional right-side lookup columns

    extra_columns = [

        column
        for column in lookup_columns
        if column not in source_columns
        and column not in df.columns
    ]

    if extra_columns:

        result = result.drop(
            columns=extra_columns
        )

    logger.info(
        "%s lookup completed | Records: %s | Missing keys: %s",
        lookup_name,
        len(result),
        missing_keys
    )

    return result

# ============================================================
# PREPARE RIDE FACT RECORDS
# ============================================================

def prepare_ride_facts(accepted_rides, lookups):

    logger.info("Ride fact preparation started")

    rides = accepted_rides[
        [
            "ride_id",
            "customer_id",
            "driver_id",
            "ride_date",
            "status",
            "requested_at",
            "cancelled_by",
            "fare",
            "distance_km",
            "duration_min",
            "rating"
        ]
    ].copy()

    if rides.empty:

        raise ValueError(
            "Accepted ride dataset is empty"
        )

    if rides["ride_id"].isna().any():

        raise ValueError(
            "Missing ride identifiers"
        )

    if not rides["ride_id"].is_unique:

        raise ValueError(
            "Duplicate ride identifiers"
        )

    # 1. Resolve customer key

    rides = resolve_surrogate_key(
        df=rides,
        lookup_df=lookups["customers"],
        source_columns=["customer_id"],
        lookup_columns=["customer_id"],
        key_column="customer_key",
        lookup_name="Customer"
    )

    # 2. Resolve driver key

    rides = resolve_surrogate_key(
        df=rides,
        lookup_df=lookups["drivers"],
        source_columns=["driver_id"],
        lookup_columns=["driver_id"],
        key_column="driver_key",
        lookup_name="Driver"
    )

    # 3. Resolve date key

    rides = resolve_surrogate_key(
        df=rides,
        lookup_df=lookups["dates"],
        source_columns=["ride_date"],
        lookup_columns=["full_date"],
        key_column="date_key",
        lookup_name="Ride date"
    )

    # 4. Resolve ride status key

    rides = resolve_surrogate_key(
        df=rides,
        lookup_df=lookups["ride_status"],
        source_columns=["status"],
        lookup_columns=["ride_status"],
        key_column="ride_status_key",
        lookup_name="Ride status"
    )

    # Rename source measures

    rides = rides.rename(
        columns={
            "fare": "fare_amount",
            "distance_km": "ride_distance_km",
            "duration_min": "ride_duration_min"
        }
    )

    # Every record represents one ride

    rides["ride_count"] = 1

    # Select final warehouse columns

    rides = rides[RIDE_FACT_COLUMNS].copy()

    if len(rides) != len(accepted_rides):

        raise ValueError(
            "Ride fact record accounting failed"
        )

    logger.info(
        "Ride fact preparation completed | Records: %s",
        len(rides)
    )

    return rides

# ============================================================
# PREPARE PAYMENT FACT RECORDS
# ============================================================

def prepare_payment_facts(
    accepted_payments,
    ride_facts,
    lookups
):

    logger.info("Payment fact preparation started")

    payments = accepted_payments[
        [
            "payment_id",
            "ride_id",
            "payment_date",
            "paid_at",
            "amount",
            "method",
            "status",
            "is_successful",
            "is_failed",
            "successful_payment_amount",
            "failed_payment_amount"
        ]
    ].copy()

    if payments.empty:

        raise ValueError(
            "Accepted payment dataset is empty"
        )

    if payments["payment_id"].isna().any():

        raise ValueError(
            "Missing payment identifiers"
        )

    if not payments["payment_id"].is_unique:

        raise ValueError(
            "Duplicate payment identifiers"
        )

    # 1. Resolve customer key through prepared rides

    payments = resolve_surrogate_key(
        df=payments,
        lookup_df=ride_facts,
        source_columns=["ride_id"],
        lookup_columns=["ride_id"],
        key_column="customer_key",
        lookup_name="Payment customer"
    )

    # 2. Resolve payment date key

    payments = resolve_surrogate_key(
        df=payments,
        lookup_df=lookups["dates"],
        source_columns=["payment_date"],
        lookup_columns=["full_date"],
        key_column="date_key",
        lookup_name="Payment date"
    )

    # 3. Resolve payment details key

    payments = resolve_surrogate_key(
        df=payments,
        lookup_df=lookups["payment_details"],
        source_columns=["method", "status"],
        lookup_columns=[
            "payment_method",
            "payment_status"
        ],
        key_column="payment_details_key",
        lookup_name="Payment details"
    )

    # Rename payment amount

    payments = payments.rename(
        columns={
            "amount": "payment_amount"
        }
    )

    # Derive payment measures

    payments["payment_attempt_count"] = 1

    payments["successful_payment_count"] = (
        payments["is_successful"].astype("int16")
    )

    payments["failed_payment_count"] = (
        payments["is_failed"].astype("int16")
    )

    # Verify payment count accounting

    valid_counts = (
        payments["successful_payment_count"]
        + payments["failed_payment_count"]
        == payments["payment_attempt_count"]
    )

    if not valid_counts.all():

        raise ValueError(
            "Payment count accounting failed"
        )

    # Verify financial accounting

    valid_amounts = (
        payments["successful_payment_amount"]
        + payments["failed_payment_amount"]
        == payments["payment_amount"]
    )

    if not valid_amounts.all():

        raise ValueError(
            "Payment financial accounting failed"
        )

    # Select final warehouse columns

    payments = payments[PAYMENT_FACT_COLUMNS].copy()

    if len(payments) != len(accepted_payments):

        raise ValueError(
            "Payment fact record accounting failed"
        )

    logger.info(
        "Payment fact preparation completed | Records: %s",
        len(payments)
    )

    return payments

# ============================================================
# PREPARE BOTH FACT DATASETS
# ============================================================

def prepare_fact_datasets(lookups):

    logger.info("Fact dataset preparation started")

    accepted_rides, accepted_payments = (
        prepare_lookup_sources()
    )

    ride_facts = prepare_ride_facts(
        accepted_rides,
        lookups
    )

    payment_facts = prepare_payment_facts(
        accepted_payments,
        ride_facts,
        lookups
    )

    logger.info(
        "Fact datasets prepared | Rides: %s | Payments: %s",
        len(ride_facts),
        len(payment_facts)
    )

    return {
        "rides": ride_facts,
        "payments": payment_facts
    }

# ============================================================
# FACT TABLE CONFIGURATION
# ============================================================

FACT_CONFIG = {

    "rides": {

        "table_name": "fact_rides",

        "columns": RIDE_FACT_COLUMNS,

        "business_key": "ride_id",

        "expected_records": 491084
    },

    "payments": {

        "table_name": "fact_payments",

        "columns": PAYMENT_FACT_COLUMNS,

        "business_key": "payment_id",

        "expected_records": 429086
    }
}

# ============================================================
# BUILD CONDITIONAL FACT UPSERT QUERY
# ============================================================

def build_fact_upsert_query(
    table_name,
    columns,
    business_key
):

    if business_key not in columns:

        raise ValueError(
            "Business key must exist in loading columns"
        )

    update_columns = [

        column
        for column in columns
        if column != business_key
    ]

    if not update_columns:

        raise ValueError(
            "At least one update column is required"
        )

    insert_columns = sql.SQL(", ").join(

        sql.Identifier(column)

        for column in columns
    )

    update_assignments = sql.SQL(", ").join(

        sql.SQL("{} = EXCLUDED.{}").format(
            sql.Identifier(column),
            sql.Identifier(column)
        )

        for column in update_columns
    )

    update_conditions = sql.SQL(" OR ").join(

        sql.SQL(
            "target.{} IS DISTINCT FROM EXCLUDED.{}"
        ).format(
            sql.Identifier(column),
            sql.Identifier(column)
        )

        for column in update_columns
    )

    query = sql.SQL("""

        INSERT INTO {}.{} AS target (
            {}
        )

        VALUES %s

        ON CONFLICT ({})

        DO UPDATE SET
            {}

        WHERE
            {}

    """).format(

        sql.Identifier("warehouse"),

        sql.Identifier(table_name),

        insert_columns,

        sql.Identifier(business_key),

        update_assignments,

        update_conditions
    )

    return query

# ============================================================
# LOAD FACT TABLE
# ============================================================

def load_fact_table(
    cursor,
    df,
    config
):

    table_name = config["table_name"]

    columns = config["columns"]

    business_key = config["business_key"]

    expected_records = config["expected_records"]

    logger.info(
        "%s loading started",
        table_name
    )

    if df.empty:

        raise ValueError(
            f"{table_name} source is empty"
        )

    if len(df) != expected_records:

        raise ValueError(
            f"Unexpected source count for {table_name}"
        )

    if df[business_key].isna().any():

        raise ValueError(
            f"{table_name} contains missing identifiers"
        )

    if not df[business_key].is_unique:

        raise ValueError(
            f"{table_name} contains duplicate identifiers"
        )

    records_before = get_table_count(
        cursor,
        table_name
    )

    logger.info(
        "%s records before load: %s",
        table_name,
        records_before
    )

    insert_query = build_fact_upsert_query(
        table_name,
        columns,
        business_key
    )

    load_stats = execute_batch_load(
        cursor=cursor,
        df=df,
        columns=columns,
        insert_query=insert_query,
        table_name=table_name
    )

    records_after = get_table_count(
        cursor,
        table_name
    )

    inserted_records = (
        records_after - records_before
    )

    updated_records = (
        load_stats["affected_records"]
        - inserted_records
    )

    skipped_records = load_stats["skipped_records"]

    checks = {

        "Expected source count": (
            len(df) == expected_records
        ),

        "All source records processed": (
            load_stats["processed_records"] == len(df)
        ),

        "Source and database counts match": (
            records_after == len(df)
        ),

        "Unique source identifiers": (
            df[business_key].is_unique
        ),

        "Valid insertion count": (
            0 <= inserted_records <= len(df)
        ),

        "Valid update count": (
            0 <= updated_records <= len(df)
        ),

        "Record accounting valid": (
            inserted_records
            + updated_records
            + skipped_records
            == len(df)
        )
    }

    if not all(checks.values()):

        failed_checks = [

            name
            for name, passed in checks.items()
            if not passed
        ]

        raise ValueError(
            f"{table_name} verification failed: "
            + ", ".join(failed_checks)
        )

    logger.info(
        "%s batch loading completed | "
        "Inserted: %s | Updated: %s | Skipped: %s",
        table_name,
        inserted_records,
        updated_records,
        skipped_records
    )

    return {

        "table_name": table_name,

        "source_records": len(df),

        "records_before": records_before,

        "records_after": records_after,

        "inserted_records": inserted_records,

        "updated_records": updated_records,

        "skipped_records": skipped_records,

        "affected_records": load_stats["affected_records"],

        "total_batches": load_stats["total_batches"],

        "checks": checks
    }

# ============================================================
# FACT RELATIONSHIP AND FINANCIAL VERIFICATION
# ============================================================

def verify_fact_integrity(cursor, facts):

    logger.info(
        "Fact relationship and financial verification started"
    )

    checks = {}

    rides = facts["rides"]

    payments = facts["payments"]

    # --------------------------------------------------------
    # 1. RIDE FACT VERIFICATION
    # --------------------------------------------------------

    cursor.execute("""

        SELECT
            COUNT(*),

            COUNT(DISTINCT ride_id),

            SUM(ride_count),

            COUNT(*) FILTER (
                WHERE ride_distance_km < 0
            ),

            COUNT(*) FILTER (
                WHERE ride_duration_min <= 0
            ),

            COUNT(*) FILTER (
                WHERE rating NOT BETWEEN 1 AND 5
            ),

            SUM(fare_amount)

        FROM warehouse.fact_rides

    """)

    (
        ride_count,
        unique_rides,
        total_ride_measure,
        negative_distances,
        invalid_durations,
        invalid_ratings,
        database_fare_total
    ) = cursor.fetchone()

    source_fare_total = rides["fare_amount"].sum()

    checks["Ride record count"] = (
        ride_count == len(rides)
    )

    checks["Unique ride identifiers"] = (
        unique_rides == ride_count
    )

    checks["Ride measure accounting"] = (
        total_ride_measure == ride_count
    )

    checks["No negative distances"] = (
        negative_distances == 0
    )

    checks["No invalid durations"] = (
        invalid_durations == 0
    )

    checks["No invalid ratings"] = (
        invalid_ratings == 0
    )

    checks["Source and database fare totals match"] = (
        database_fare_total == source_fare_total
    )

    # --------------------------------------------------------
    # 2. PAYMENT FACT VERIFICATION
    # --------------------------------------------------------

    cursor.execute("""

        SELECT
            COUNT(*),

            COUNT(DISTINCT payment_id),

            SUM(payment_attempt_count),

            SUM(successful_payment_count),

            SUM(failed_payment_count),

            SUM(payment_amount),

            SUM(successful_payment_amount),

            SUM(failed_payment_amount),

            COUNT(*) FILTER (
                WHERE payment_amount <= 0
            )

        FROM warehouse.fact_payments

    """)

    (
        payment_count,
        unique_payments,
        total_attempts,
        successful_count,
        failed_count,
        attempted_amount,
        successful_amount,
        failed_amount,
        invalid_amounts
    ) = cursor.fetchone()

    checks["Payment record count"] = (
        payment_count == len(payments)
    )

    checks["Unique payment identifiers"] = (
        unique_payments == payment_count
    )

    checks["Payment attempt accounting"] = (
        total_attempts == payment_count
    )

    checks["Successful payment count"] = (
        successful_count == 416207
    )

    checks["Failed payment count"] = (
        failed_count == 12879
    )

    checks["Payment status accounting"] = (
        successful_count + failed_count
        == total_attempts
    )

    checks["No invalid payment amounts"] = (
        invalid_amounts == 0
    )

    # --------------------------------------------------------
    # 3. FINANCIAL RECONCILIATION
    # --------------------------------------------------------

    checks["Successful payment amount"] = (
        successful_amount == Decimal("114943459.81")
    )

    checks["Failed payment amount"] = (
        failed_amount == Decimal("3555727.75")
    )

    checks["Total attempted amount"] = (
        attempted_amount == Decimal("118499187.56")
    )

    checks["Source payment amount matches database"] = (
        attempted_amount
        == payments["payment_amount"].sum()
    )

    checks["Source successful amount matches database"] = (
        successful_amount
        == payments["successful_payment_amount"].sum()
    )

    checks["Source failed amount matches database"] = (
        failed_amount
        == payments["failed_payment_amount"].sum()
    )

    checks["Financial reconciliation"] = (
        successful_amount + failed_amount
        == attempted_amount
    )

    # --------------------------------------------------------
    # 4. CROSS-FACT RELATIONSHIPS
    # --------------------------------------------------------

    cursor.execute("""

        SELECT
            COUNT(*) FILTER (
                WHERE r.ride_id IS NULL
            ),

            COUNT(*) FILTER (
                WHERE p.customer_key
                    IS DISTINCT FROM r.customer_key
            ),

            COUNT(*) FILTER (
                WHERE p.paid_at < r.requested_at
            )

        FROM warehouse.fact_payments AS p

        LEFT JOIN warehouse.fact_rides AS r
            ON p.ride_id = r.ride_id

    """)

    (
        missing_rides,
        mismatched_customers,
        payments_before_rides
    ) = cursor.fetchone()

    checks["All payments reference existing rides"] = (
        missing_rides == 0
    )

    checks["Ride and payment customers match"] = (
        mismatched_customers == 0
    )

    checks["No payments before ride request"] = (
        payments_before_rides == 0
    )

    # --------------------------------------------------------
    # 5. DATE KEY VERIFICATION
    # --------------------------------------------------------

    cursor.execute("""

        SELECT COUNT(*)

        FROM warehouse.fact_rides AS r

        JOIN warehouse.dim_date AS d
            ON r.date_key = d.date_key

        WHERE r.requested_at::DATE <> d.full_date

    """)

    checks["Correct ride date mappings"] = (
        cursor.fetchone()[0] == 0
    )

    cursor.execute("""

        SELECT COUNT(*)

        FROM warehouse.fact_payments AS p

        JOIN warehouse.dim_date AS d
            ON p.date_key = d.date_key

        WHERE p.paid_at::DATE <> d.full_date

    """)

    checks["Correct payment date mappings"] = (
        cursor.fetchone()[0] == 0
    )

    # --------------------------------------------------------
    # 6. PAYMENT STATUS CONSISTENCY
    # --------------------------------------------------------

    cursor.execute("""

        SELECT COUNT(*)

        FROM warehouse.fact_payments AS p

        JOIN warehouse.dim_payment_details AS d
            ON p.payment_details_key
             = d.payment_details_key

        WHERE
            (
                d.payment_status = 'Success'
                AND (
                    p.successful_payment_count <> 1
                    OR p.failed_payment_count <> 0
                )
            )

            OR

            (
                d.payment_status = 'Failed'
                AND (
                    p.successful_payment_count <> 0
                    OR p.failed_payment_count <> 1
                )
            )

    """)

    checks["Payment status indicators consistent"] = (
        cursor.fetchone()[0] == 0
    )

    # --------------------------------------------------------
    # 7. COMPLETED RIDE BUSINESS RULES
    # --------------------------------------------------------

    cursor.execute("""

        SELECT COUNT(*)

        FROM warehouse.fact_rides AS r

        JOIN warehouse.dim_ride_status AS s
            ON r.ride_status_key = s.ride_status_key

        WHERE s.ride_status = 'Completed'

          AND (
              r.fare_amount IS NULL
              OR r.fare_amount <= 0
              OR r.ride_duration_min IS NULL
              OR r.ride_duration_min <= 0
          )

    """)

    checks["Completed ride measures valid"] = (
        cursor.fetchone()[0] == 0
    )

    # --------------------------------------------------------
    # 8. TOTAL FACT RECORD ACCOUNTING
    # --------------------------------------------------------

    checks["Total fact record accounting"] = (
        ride_count + payment_count == 920170
    )

    # --------------------------------------------------------
    # FINAL VALIDATION
    # --------------------------------------------------------

    if not all(checks.values()):

        failed_checks = [

            name
            for name, passed in checks.items()
            if not passed
        ]

        raise ValueError(
            "Fact integrity verification failed: "
            + ", ".join(failed_checks)
        )

    logger.info(
        "Fact integrity verification completed | "
        "Passed checks: %s/%s",
        sum(checks.values()),
        len(checks)
    )

    return {

        "checks": checks,

        "ride_count": ride_count,

        "payment_count": payment_count,

        "total_fare": database_fare_total,

        "successful_count": successful_count,

        "failed_count": failed_count,

        "successful_amount": successful_amount,

        "failed_amount": failed_amount,

        "attempted_amount": attempted_amount
    }

# ============================================================
# EXECUTE COMPLETE FACT LOADING
# ============================================================

def load_all_facts():

    start_time = perf_counter()

    logger.info("Complete fact loading started")

    try:

        # Retrieve dimension lookups

        with closing(get_connection()) as connection:

            connection.set_session(readonly=True)

            with connection.cursor() as cursor:

                lookups = load_dimension_lookups(
                    cursor
                )

        # Prepare transformed fact records

        facts = prepare_fact_datasets(
            lookups
        )

        # Start warehouse loading transaction

        with closing(get_connection()) as connection:

            with connection:

                with connection.cursor() as cursor:

                    logger.info(
                        "Fact loading transaction started"
                    )

                    # Load rides

                    ride_result = load_fact_table(
                        cursor=cursor,
                        df=facts["rides"],
                        config=FACT_CONFIG["rides"]
                    )

                    # Load payments

                    payment_result = load_fact_table(
                        cursor=cursor,
                        df=facts["payments"],
                        config=FACT_CONFIG["payments"]
                    )

                    # Verify both fact tables

                    integrity = verify_fact_integrity(
                        cursor,
                        facts
                    )

        # Transaction committed successfully

        duration = perf_counter() - start_time

        logger.info(
            "Fact loading committed successfully | "
            "Rides: %s | Payments: %s | "
            "Duration: %.4f seconds",
            ride_result["records_after"],
            payment_result["records_after"],
            duration
        )

        return {

            "rides": ride_result,

            "payments": payment_result,

            "integrity": integrity,

            "execution_time": round(duration, 4)
        }

    except Exception:

        logger.exception(
            "Fact loading failed"
        )

        raise


# ============================================================
# DISPLAY FACT LOADING RESULTS
# ============================================================

def display_fact_result(result):

    print("\n" + "=" * 80)

    print(f"FACT TABLE LOAD: {result['table_name']}")

    print("=" * 80)

    print(
        f"Source records: "
        f"{result['source_records']:,}"
    )

    print(
        f"Records before load: "
        f"{result['records_before']:,}"
    )

    print(
        f"Total batches: "
        f"{result['total_batches']:,}"
    )

    print(
        f"Affected records: "
        f"{result['affected_records']:,}"
    )

    print(
        f"Inserted records: "
        f"{result['inserted_records']:,}"
    )

    print(
        f"Updated records: "
        f"{result['updated_records']:,}"
    )

    print(
        f"Skipped records: "
        f"{result['skipped_records']:,}"
    )

    print(
        f"Total database records: "
        f"{result['records_after']:,}"
    )

    print("\nVERIFICATION")

    print("-" * 80)

    for name, passed in result["checks"].items():

        status = "PASS" if passed else "FAIL"

        print(f"{name:<60} | {status}")

# ============================================================
# MAIN EXECUTION
# ============================================================

def main():

    print("=" * 80)

    print("RIDE-SHARING FACT TABLE LOADING")

    print("=" * 80)

    result = load_all_facts()

    display_fact_result(result["rides"])

    display_fact_result(result["payments"])

    integrity = result["integrity"]

    print("\n" + "=" * 80)

    print("FINANCIAL RECONCILIATION")

    print("=" * 80)

    print(
        f"Total ride fares: "
        f"INR {integrity['total_fare']:,.2f}"
    )

    print(
        f"Successful payments: "
        f"{integrity['successful_count']:,}"
    )

    print(
        f"Failed payments: "
        f"{integrity['failed_count']:,}"
    )

    print(
        f"Successful amount: "
        f"INR {integrity['successful_amount']:,.2f}"
    )

    print(
        f"Failed amount: "
        f"INR {integrity['failed_amount']:,.2f}"
    )

    print(
        f"Attempted amount: "
        f"INR {integrity['attempted_amount']:,.2f}"
    )

    print("\n" + "=" * 80)

    print("FACT INTEGRITY VERIFICATION")

    print("=" * 80)

    for name, passed in integrity["checks"].items():

        status = "PASS" if passed else "FAIL"

        print(f"{name:<60} | {status}")

    all_checks = [

        *result["rides"]["checks"].values(),

        *result["payments"]["checks"].values(),

        *integrity["checks"].values()
    ]

    passed = sum(
        bool(value)
        for value in all_checks
    )

    total_records = (
        integrity["ride_count"]
        + integrity["payment_count"]
    )

    print("\n" + "=" * 80)

    print("FINAL FACT LOADING SUMMARY")

    print("=" * 80)

    print(
        f"Ride records: "
        f"{integrity['ride_count']:,}"
    )

    print(
        f"Payment records: "
        f"{integrity['payment_count']:,}"
    )

    print(
        f"Total fact records: "
        f"{total_records:,}"
    )

    print(
        f"Passed checks: "
        f"{passed}/{len(all_checks)}"
    )

    print(
        f"Failed checks: "
        f"{len(all_checks) - passed}"
    )

    print(
        f"Execution time: "
        f"{result['execution_time']} seconds"
    )

    print("Transaction: COMMITTED")

    print("Status: PASSED")

    print("=" * 80)


if __name__ == "__main__":

    main()