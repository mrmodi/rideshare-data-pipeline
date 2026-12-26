"""Load transformed dimension records into PostgreSQL."""

import pandas as pd

from src.transformation.ride_transformer import (
    load_rides,
    transform_rides
)

from src.transformation.payment_transformer import (
    load_payments,
    transform_payments
)

import argparse

from contextlib import closing
from time import perf_counter

from psycopg2 import sql

from src.config.settings import WAREHOUSE_SCHEMA

from src.database.connection import get_connection

from src.loading.common_loading import (
    execute_batch_load,
    get_table_count,
    prepare_record_batches,
    validate_loading_columns
)

from src.transformation.customer_transformer import (
    load_customers,
    transform_customers
)

from src.transformation.driver_transformer import (
    load_drivers,
    transform_drivers
)

from src.utils.logger import get_logger


logger = get_logger(__name__)

# ============================================================
# CUSTOMER UPSERT QUERY
# ============================================================

CUSTOMER_UPSERT_QUERY = """

    INSERT INTO warehouse.dim_customer AS target (
        customer_id,
        name,
        city,
        signup_date,
        signup_year,
        signup_month
    )

    VALUES %s

    ON CONFLICT (customer_id)
    DO UPDATE SET

        name = EXCLUDED.name,
        city = EXCLUDED.city,
        signup_date = EXCLUDED.signup_date,
        signup_year = EXCLUDED.signup_year,
        signup_month = EXCLUDED.signup_month

    WHERE

        target.name IS DISTINCT FROM EXCLUDED.name

        OR target.city IS DISTINCT FROM EXCLUDED.city

        OR target.signup_date IS DISTINCT FROM EXCLUDED.signup_date

        OR target.signup_year IS DISTINCT FROM EXCLUDED.signup_year

        OR target.signup_month IS DISTINCT FROM EXCLUDED.signup_month

"""

# ============================================================
# DRIVER UPSERT QUERY
# ============================================================

DRIVER_UPSERT_QUERY = """

    INSERT INTO warehouse.dim_driver AS target (
        driver_id,
        name,
        city,
        vehicle_type,
        join_date,
        join_year,
        join_month
    )

    VALUES %s

    ON CONFLICT (driver_id)
    DO UPDATE SET

        name = EXCLUDED.name,
        city = EXCLUDED.city,
        vehicle_type = EXCLUDED.vehicle_type,
        join_date = EXCLUDED.join_date,
        join_year = EXCLUDED.join_year,
        join_month = EXCLUDED.join_month

    WHERE

        target.name IS DISTINCT FROM EXCLUDED.name

        OR target.city IS DISTINCT FROM EXCLUDED.city

        OR target.vehicle_type IS DISTINCT FROM EXCLUDED.vehicle_type

        OR target.join_date IS DISTINCT FROM EXCLUDED.join_date

        OR target.join_year IS DISTINCT FROM EXCLUDED.join_year

        OR target.join_month IS DISTINCT FROM EXCLUDED.join_month

"""

# ============================================================
# RIDE STATUS INSERT QUERY
# ============================================================

RIDE_STATUS_INSERT_QUERY = """

    INSERT INTO warehouse.dim_ride_status (
        ride_status
    )

    VALUES %s

    ON CONFLICT (ride_status)

    DO NOTHING

"""


# ============================================================
# PAYMENT DETAILS INSERT QUERY
# ============================================================

PAYMENT_DETAILS_INSERT_QUERY = """

    INSERT INTO warehouse.dim_payment_details (
        payment_method,
        payment_status
    )

    VALUES %s

    ON CONFLICT (
        payment_method,
        payment_status
    )

    DO NOTHING

"""

# ============================================================
# DIMENSION CONFIGURATION
# ============================================================

DIMENSION_CONFIG = {

    "customer": {

        "table_name": "dim_customer",

        "columns": [
            "customer_id",
            "name",
            "city",
            "signup_date",
            "signup_year",
            "signup_month"
        ],

        "business_key": "customer_id",

        "date_column": "signup_date",

        "load_function": load_customers,

        "transform_function": transform_customers,

        "insert_query": CUSTOMER_UPSERT_QUERY,

        "expected_records": 49000
    },

    "driver": {

        "table_name": "dim_driver",

        "columns": [
            "driver_id",
            "name",
            "city",
            "vehicle_type",
            "join_date",
            "join_year",
            "join_month"
        ],

        "business_key": "driver_id",

        "date_column": "join_date",

        "load_function": load_drivers,

        "transform_function": transform_drivers,

        "insert_query": DRIVER_UPSERT_QUERY,

        "expected_records": 10000
    }
}

# ============================================================
# PREPARE DIMENSION DATA
# ============================================================

def prepare_dimension_data(config):

    table_name = config["table_name"]

    columns = config["columns"]

    business_key = config["business_key"]

    date_column = config["date_column"]

    logger.info("%s source loading started",table_name)

    raw_df = config["load_function"]()

    transformation = config["transform_function"](raw_df)

    accepted = transformation["accepted"]

    if accepted.empty:

        raise ValueError(
            f"{table_name} contains no accepted records"
        )

    validate_loading_columns(
        accepted,
        columns
    )

    df = accepted[columns].copy()

    # Convert Pandas timestamps into Python date objects
    df[date_column] = df[date_column].dt.date

    if df[business_key].isna().any():

        raise ValueError(
            f"{table_name} contains missing business keys"
        )

    if df[business_key].duplicated().any():

        raise ValueError(
            f"{table_name} contains duplicate business keys"
        )

    if len(df) != config["expected_records"]:

        raise ValueError(
            f"Unexpected record count for {table_name}"
        )

    logger.info(
        "%s ready for loading | Records: %s",
        table_name,
        len(df)
    )

    return df


# ============================================================
# VERIFY DIMENSION RECORDS
# ============================================================

def verify_dimension_records(
    cursor,
    df,
    config,
    records_before,
    load_stats
):

    table_name = config["table_name"]

    columns = config["columns"]

    business_key = config["business_key"]

    query = sql.SQL(
        "SELECT {} FROM {}.{}"
    ).format(

        sql.SQL(", ").join(
            sql.Identifier(column)
            for column in columns
        ),

        sql.Identifier(WAREHOUSE_SCHEMA),

        sql.Identifier(table_name)
    )

    cursor.execute(query)

    database_records = cursor.fetchall()

    source_records = set()

    for batch in prepare_record_batches(df, columns):

        source_records.update(batch)

    database_record_set = set(database_records)

    missing_records = source_records - database_record_set

    extra_records = database_record_set - source_records

    records_after = len(database_records)

    inserted_records = records_after - records_before

    updated_records = (
        load_stats["affected_records"] - inserted_records
    )

    skipped_records = load_stats["skipped_records"]

    key_position = columns.index(business_key)

    database_keys = [
        row[key_position]
        for row in database_records
    ]

    checks = {

        "Expected source count": (
            len(df) == config["expected_records"]
        ),

        "Source and database counts match": (
            len(df) == records_after
        ),

        "All source records processed": (
            load_stats["processed_records"] == len(df)
        ),

        "Unique source records": (
            len(source_records) == len(df)
        ),

        "Unique database business keys": (
            len(database_keys) == len(set(database_keys))
        ),

        "No missing database records": (
            len(missing_records) == 0
        ),

        "No unexpected database records": (
            len(extra_records) == 0
        ),

        "All record values match": (
            source_records == database_record_set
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

    return {

        "records_before": records_before,

        "records_after": records_after,

        "inserted_records": inserted_records,

        "updated_records": updated_records,

        "skipped_records": skipped_records,

        "missing_records": len(missing_records),

        "extra_records": len(extra_records),

        "checks": checks
    }

# ============================================================
# LOAD DIMENSION
# ============================================================

def load_dimension(dimension_name):

    start_time = perf_counter()

    if dimension_name not in DIMENSION_CONFIG:

        raise ValueError(
            f"Unsupported dimension: {dimension_name}"
        )

    config = DIMENSION_CONFIG[dimension_name]

    table_name = config["table_name"]

    logger.info(
        "%s loading started",
        table_name
    )

    try:

        df = prepare_dimension_data(config)

        with closing(get_connection()) as connection:

            with connection:

                with connection.cursor() as cursor:

                    records_before = get_table_count(
                        cursor,
                        table_name
                    )

                    logger.info(
                        "%s records before load: %s",
                        table_name,
                        records_before
                    )

                    load_stats = execute_batch_load(
                        cursor=cursor,
                        df=df,
                        columns=config["columns"],
                        insert_query=config["insert_query"],
                        table_name=table_name
                    )

                    verification = verify_dimension_records(
                        cursor,
                        df,
                        config,
                        records_before,
                        load_stats
                    )

                    checks = verification["checks"]

                    if not all(checks.values()):

                        failed_checks = [
                            name
                            for name, passed in checks.items()
                            if not passed
                        ]

                        raise ValueError(
                            "Dimension verification failed: "
                            + ", ".join(failed_checks)
                        )

        duration = perf_counter() - start_time

        logger.info(
            "%s committed successfully | "
            "Inserted: %s | Updated: %s | "
            "Skipped: %s | Total: %s",
            table_name,
            verification["inserted_records"],
            verification["updated_records"],
            verification["skipped_records"],
            verification["records_after"]
        )

        return {
            "table_name": table_name,
            "load_stats": load_stats,
            "verification": verification,
            "execution_time": round(duration, 4)
        }

    except Exception:

        logger.exception(
            "%s loading failed",
            table_name
        )

        raise

# ============================================================
# PREPARE ACCEPTED RIDES AND PAYMENTS
# ============================================================

def prepare_lookup_sources():

    logger.info(
        "Preparing transformed lookup source records"
    )

    customers = transform_customers(
        load_customers()
    )

    drivers = transform_drivers(
        load_drivers()
    )

    raw_payments = load_payments()

    rides = transform_rides(
        load_rides(),
        customers["accepted"],
        drivers["accepted"],
        raw_payments[["ride_id"]]
    )

    payments = transform_payments(
        raw_payments,
        rides["accepted"],
        rides["quarantined"]
    )

    accepted_rides = rides["accepted"]

    accepted_payments = payments["accepted"]

    if accepted_rides.empty:

        raise ValueError(
            "Accepted ride dataset is empty"
        )

    if accepted_payments.empty:

        raise ValueError(
            "Accepted payment dataset is empty"
        )

    logger.info(
        "Lookup sources prepared | Rides: %s | Payments: %s",
        len(accepted_rides),
        len(accepted_payments)
    )

    return accepted_rides, accepted_payments

# ============================================================
# PREPARE RIDE STATUS DIMENSION
# ============================================================

def prepare_ride_status(accepted_rides):

    df = (
        accepted_rides[["status"]]
        .drop_duplicates()
        .rename(
            columns={
                "status": "ride_status"
            }
        )
        .sort_values("ride_status")
        .reset_index(drop=True)
    )

    if df["ride_status"].isna().any():

        raise ValueError(
            "Missing ride status detected"
        )

    expected_statuses = {
        "Completed",
        "Cancelled"
    }

    if set(df["ride_status"]) != expected_statuses:

        raise ValueError(
            "Unexpected ride status categories"
        )

    return df


# ============================================================
# PREPARE PAYMENT DETAILS DIMENSION
# ============================================================

def prepare_payment_details(accepted_payments):

    df = (
        accepted_payments[["method", "status"]]
        .drop_duplicates()
        .rename(
            columns={
                "method": "payment_method",
                "status": "payment_status"
            }
        )
        .sort_values([
            "payment_method",
            "payment_status"
        ])
        .reset_index(drop=True)
    )

    if df.isna().any().any():

        raise ValueError(
            "Missing payment details detected"
        )

    expected_methods = {
        "UPI",
        "Card",
        "Cash",
        "Wallet"
    }

    expected_statuses = {
        "Success",
        "Failed"
    }

    expected_combinations = {

        (method, status)

        for method in expected_methods

        for status in expected_statuses

    }

    actual_combinations = set(
        df.itertuples(
            index=False,
            name=None
        )
    )

    if actual_combinations != expected_combinations:

        raise ValueError(
            "Unexpected payment method and status combinations"
        )

    return df

# ============================================================
# LOAD AND VERIFY LOOKUP DIMENSION
# ============================================================

def load_lookup_table(
    cursor,
    df,
    table_name,
    columns,
    insert_query
):

    validate_loading_columns(df, columns)

    if df.empty:

        raise ValueError(
            f"{table_name} source is empty"
        )

    records_before = get_table_count(
        cursor,
        table_name
    )

    select_query = sql.SQL(
        "SELECT {} FROM {}.{}"
    ).format(

        sql.SQL(", ").join(
            sql.Identifier(column)
            for column in columns
        ),

        sql.Identifier(WAREHOUSE_SCHEMA),

        sql.Identifier(table_name)
    )

    cursor.execute(select_query)

    existing_records = set(cursor.fetchall())

    source_records = set(
        df[columns].itertuples(
            index=False,
            name=None
        )
    )

    new_records = source_records - existing_records

    new_df = pd.DataFrame(
        sorted(new_records),
        columns=columns
    )

    stats = execute_batch_load(
        cursor=cursor,
        df=new_df,
        columns=columns,
        insert_query=insert_query,
        table_name=table_name
    )

    cursor.execute(select_query)

    database_records = cursor.fetchall()

    database_record_set = set(database_records)

    records_after = len(database_records)

    inserted_records = stats["affected_records"]

    skipped_records = len(df) - inserted_records

    checks = {

        "Unique source combinations": (
            len(df) == len(source_records)
        ),

        "Source and database counts match": (
            len(df) == records_after
        ),

        "Unique database combinations": (
            len(database_record_set) == records_after
        ),

        "All record values match": (
            source_records == database_record_set
        ),

        "No missing records": (
            len(source_records - database_record_set) == 0
        ),

        "No unexpected records": (
            len(database_record_set - source_records) == 0
        ),

        "Insertion accounting valid": (
            records_before + inserted_records
            == records_after
        ),

        "Source accounting valid": (
            inserted_records + skipped_records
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

    return {

        "table_name": table_name,

        "source_records": len(df),

        "records_before": records_before,

        "inserted_records": inserted_records,

        "skipped_records": skipped_records,

        "records_after": records_after,

        "checks": checks
    }

# ============================================================
# LOAD BOTH LOOKUP DIMENSIONS
# ============================================================

def load_lookup_dimensions():

    start_time = perf_counter()

    logger.info(
        "Lookup dimension loading started"
    )

    try:

        accepted_rides, accepted_payments = (
            prepare_lookup_sources()
        )

        ride_status_df = prepare_ride_status(
            accepted_rides
        )

        payment_details_df = prepare_payment_details(
            accepted_payments
        )

        logger.info(
            "Distinct ride statuses: %s",
            len(ride_status_df)
        )

        logger.info(
            "Distinct payment combinations: %s",
            len(payment_details_df)
        )

        with closing(get_connection()) as connection:

            with connection:

                with connection.cursor() as cursor:

                    ride_result = load_lookup_table(
                        cursor=cursor,
                        df=ride_status_df,
                        table_name="dim_ride_status",
                        columns=["ride_status"],
                        insert_query=RIDE_STATUS_INSERT_QUERY
                    )

                    payment_result = load_lookup_table(
                        cursor=cursor,
                        df=payment_details_df,
                        table_name="dim_payment_details",
                        columns=[
                            "payment_method",
                            "payment_status"
                        ],
                        insert_query=PAYMENT_DETAILS_INSERT_QUERY
                    )

        duration = perf_counter() - start_time

        logger.info(
            "Lookup dimensions committed successfully | "
            "Ride statuses: %s | Payment details: %s | "
            "Duration: %.4f seconds",
            ride_result["records_after"],
            payment_result["records_after"],
            duration
        )

        return {
            "results": [
                ride_result,
                payment_result
            ],
            "execution_time": round(duration, 4)
        }

    except Exception:

        logger.exception(
            "Lookup dimension loading failed"
        )

        raise

# ============================================================
# DISPLAY LOOKUP RESULTS
# ============================================================

def display_lookup_results(result):

    total_checks = 0

    passed_checks = 0

    for item in result["results"]:

        print("\n" + "=" * 75)

        print(
            f"DIMENSION LOAD: {item['table_name']}"
        )

        print("=" * 75)

        print(
            f"Source records: {item['source_records']:,}"
        )

        print(
            f"Records before load: {item['records_before']:,}"
        )

        print(
            f"Inserted records: {item['inserted_records']:,}"
        )

        print(
            f"Skipped records: {item['skipped_records']:,}"
        )

        print(
            f"Total database records: {item['records_after']:,}"
        )

        print("\nVERIFICATION")

        print("-" * 75)

        checks = item["checks"]

        for name, passed in checks.items():

            status = "PASS" if passed else "FAIL"

            print(f"{name:<55} | {status}")

        total_checks += len(checks)

        passed_checks += sum(checks.values())

    print("\n" + "=" * 75)

    print("FINAL LOOKUP DIMENSION VERIFICATION")

    print("=" * 75)

    print(
        f"Passed checks: {passed_checks}/{total_checks}"
    )

    print(
        f"Failed checks: {total_checks - passed_checks}"
    )

    print(
        f"Execution time: {result['execution_time']} seconds"
    )

    print("Status: PASSED")

    print("=" * 75)

# ============================================================
# MAIN EXECUTION
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="Load warehouse dimensions"
    )

    parser.add_argument(
        "dimension",
        choices=list(DIMENSION_CONFIG.keys()) + ["lookups"],
        help="Dimension to load"
    )

    args = parser.parse_args()

    if args.dimension == "lookups":

        result = load_lookup_dimensions()

        display_lookup_results(result)

        return

    result = load_dimension(args.dimension)

    stats = result["load_stats"]

    verification = result["verification"]

    checks = verification["checks"]

    print("\n" + "=" * 75)

    print(f"DIMENSION LOAD: {result['table_name']}")

    print("=" * 75)

    print(
        f"Source records: "
        f"{stats['source_records']:,}"
    )

    print(
        f"Records before load: "
        f"{verification['records_before']:,}"
    )

    print(
        f"Processed records: "
        f"{stats['processed_records']:,}"
    )

    print(
        f"Total batches: "
        f"{stats['total_batches']:,}"
    )

    print(
        f"Affected records: "
        f"{stats['affected_records']:,}"
    )

    print(
        f"Inserted records: "
        f"{verification['inserted_records']:,}"
    )

    print(
        f"Updated records: "
        f"{verification['updated_records']:,}"
    )

    print(
        f"Skipped records: "
        f"{verification['skipped_records']:,}"
    )

    print(
        f"Total database records: "
        f"{verification['records_after']:,}"
    )

    print(
        f"Missing records: "
        f"{verification['missing_records']:,}"
    )

    print(
        f"Unexpected records: "
        f"{verification['extra_records']:,}"
    )

    print("\nDIMENSION VERIFICATION")

    print("-" * 75)

    for name, passed in checks.items():

        status = "PASS" if passed else "FAIL"

        print(f"{name:<55} | {status}")

    print("-" * 75)

    print(
        f"Passed checks: "
        f"{sum(checks.values())}/{len(checks)}"
    )

    print("Status: PASSED")

    print(
        f"Execution time: "
        f"{result['execution_time']} seconds"
    )

    print("=" * 75)


if __name__ == "__main__":
    main()