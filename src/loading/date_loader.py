"""Load and verify the warehouse date dimension."""

from contextlib import closing
from datetime import date
from time import perf_counter

from src.config.settings import (
    DATE_DIMENSION_START,
    DATE_DIMENSION_END
)

from src.database.connection import get_connection
from src.utils.logger import get_logger


logger = get_logger(__name__)


# ============================================================
# CALCULATE EXPECTED RECORDS
# ============================================================

def calculate_expected_dates(start_date, end_date):

    start = date.fromisoformat(start_date)

    end = date.fromisoformat(end_date)

    if start > end:

        raise ValueError("Start date cannot be greater than end date")

    return (end - start).days + 1


# ============================================================
# GET EXISTING DATE COUNT
# ============================================================

def get_date_count(cursor):

    cursor.execute("""
        SELECT COUNT(*)
        FROM warehouse.dim_date
    """)

    return cursor.fetchone()[0]


# ============================================================
# INSERT DATE DIMENSION
# ============================================================

def insert_dates(cursor, start_date, end_date):

    query = """
        WITH date_series AS (

            SELECT gs::DATE AS full_date

            FROM generate_series(
                %s::TIMESTAMP,
                %s::TIMESTAMP,
                INTERVAL '1 day'
            ) AS gs

        )

        INSERT INTO warehouse.dim_date (
            date_key,
            full_date,
            year,
            quarter,
            month,
            month_name,
            day,
            day_of_week,
            day_name,
            is_weekend
        )

        SELECT
            TO_CHAR(full_date, 'YYYYMMDD')::INTEGER,
            full_date,
            EXTRACT(YEAR FROM full_date)::SMALLINT,
            EXTRACT(QUARTER FROM full_date)::SMALLINT,
            EXTRACT(MONTH FROM full_date)::SMALLINT,
            TO_CHAR(full_date, 'FMMonth'),
            EXTRACT(DAY FROM full_date)::SMALLINT,
            EXTRACT(ISODOW FROM full_date)::SMALLINT,
            TO_CHAR(full_date, 'FMDay'),
            EXTRACT(ISODOW FROM full_date) IN (6, 7)

        FROM date_series

        ORDER BY full_date

        ON CONFLICT (date_key)
        DO NOTHING
    """

    cursor.execute(query,(start_date, end_date))

    return cursor.rowcount


# ============================================================
# VERIFY DATE DIMENSION
# ============================================================

def verify_date_dimension(
    cursor,
    start_date,
    end_date,
    records_before,
    inserted_records
):

    expected_records = calculate_expected_dates(start_date,end_date)

    cursor.execute("""
        SELECT
            COUNT(*),

            COUNT(DISTINCT date_key),

            COUNT(DISTINCT full_date),

            MIN(full_date),

            MAX(full_date),

            COUNT(*) FILTER (WHERE date_key <>TO_CHAR(full_date, 'YYYYMMDD')::INTEGER),

            COUNT(*) FILTER (
                WHERE year <> EXTRACT(YEAR FROM full_date)
                   OR quarter <> EXTRACT(QUARTER FROM full_date)
                   OR month <> EXTRACT(MONTH FROM full_date)
                   OR day <> EXTRACT(DAY FROM full_date)
            ),

            COUNT(*) FILTER (
                WHERE day_of_week <>
                    EXTRACT(ISODOW FROM full_date)
            ),

            COUNT(*) FILTER (
                WHERE is_weekend <>
                    (EXTRACT(ISODOW FROM full_date) IN (6, 7))
            ),

            COUNT(*) FILTER (
                WHERE month_name <> TO_CHAR(full_date, 'FMMonth')
                   OR day_name <> TO_CHAR(full_date, 'FMDay')
            )

        FROM warehouse.dim_date
    """)

    result = cursor.fetchone()

    (
        total_records,
        unique_date_keys,
        unique_dates,
        minimum_date,
        maximum_date,
        invalid_date_keys,
        invalid_date_parts,
        invalid_weekdays,
        invalid_weekends,
        invalid_names
    ) = result

    checks = {

        "Expected record count": (total_records == expected_records),

        "Unique date keys": (unique_date_keys == total_records),

        "Unique calendar dates": (unique_dates == total_records),

        "Correct starting date": (minimum_date == date.fromisoformat(start_date)),

        "Correct ending date": (maximum_date == date.fromisoformat(end_date)),

        "Valid date keys": (invalid_date_keys == 0),

        "Valid calendar attributes": (invalid_date_parts == 0),

        "Valid day of week": (invalid_weekdays == 0),

        "Correct weekend identification": (invalid_weekends == 0),

        "Correct month and day names": (invalid_names == 0),

        "Insertion accounting": (records_before + inserted_records == total_records)
    }

    return {
        "total_records": total_records,
        "unique_date_keys": unique_date_keys,
        "unique_dates": unique_dates,
        "minimum_date": minimum_date,
        "maximum_date": maximum_date,
        "checks": checks
    }


# ============================================================
# LOAD DATE DIMENSION
# ============================================================

def load_date_dimension():

    start_time = perf_counter()

    logger.info("Date dimension loading started")

    try:

        with closing(get_connection()) as connection:

            with connection:

                with connection.cursor() as cursor:

                    records_before = get_date_count(cursor)

                    logger.info("Existing date records: %s",records_before)

                    inserted_records = insert_dates(
                        cursor,
                        DATE_DIMENSION_START,
                        DATE_DIMENSION_END
                    )

                    logger.info(
                        "Date records inserted: %s",
                        inserted_records
                    )

                    verification = verify_date_dimension(
                        cursor,
                        DATE_DIMENSION_START,
                        DATE_DIMENSION_END,
                        records_before,
                        inserted_records
                    )

                    checks = verification["checks"]

                    if not all(checks.values()):

                        failed_checks = [
                            name
                            for name, passed in checks.items()
                            if not passed
                        ]

                        raise ValueError(
                            "Date verification failed: "
                            + ", ".join(failed_checks)
                        )

        duration = perf_counter() - start_time

        logger.info(
            "Date dimension committed successfully | "
            "Inserted: %s | Total: %s | Duration: %.4f seconds",
            inserted_records,
            verification["total_records"],
            duration
        )

        return {
            "records_before": records_before,
            "inserted_records": inserted_records,
            "verification": verification,
            "execution_time": round(duration, 4)
        }

    except Exception:

        logger.exception(
            "Date dimension loading failed"
        )

        raise


# ============================================================
# DISPLAY RESULTS
# ============================================================

def main():

    print("=" * 70)
    print("DATE DIMENSION LOADING")
    print("=" * 70)

    result = load_date_dimension()

    verification = result["verification"]

    checks = verification["checks"]

    print(
        f"Records before load: "
        f"{result['records_before']:,}"
    )

    print(
        f"Inserted records: "
        f"{result['inserted_records']:,}"
    )

    print(
        f"Total records: "
        f"{verification['total_records']:,}"
    )

    print(
        f"Unique date keys: "
        f"{verification['unique_date_keys']:,}"
    )

    print(
        f"Unique dates: "
        f"{verification['unique_dates']:,}"
    )

    print("Minimum date:", verification["minimum_date"])

    print("Maximum date:", verification["maximum_date"])

    print("\nDATE DIMENSION VERIFICATION")
    print("-" * 70)

    for name, passed in checks.items():

        status = "PASS" if passed else "FAIL"

        print(f"{name:<50} | {status}")

    print("-" * 70)

    print(
        f"Passed checks: "
        f"{sum(checks.values())}/{len(checks)}"
    )

    print("Status: PASSED")

    print(
        f"Execution time: "
        f"{result['execution_time']} seconds"
    )

    print("=" * 70)


if __name__ == "__main__":
    main()