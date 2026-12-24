"""Profile raw ride data before transformation."""

import time

import ijson
import pandas as pd

from src.config.settings import RAW_RIDES_FILE

from src.profiling.common_profiling import (
    profile_structure,
    profile_missing_values,
    profile_duplicates,
    profile_identifier,
    profile_text_column,
    profile_categories,
    profile_date_column,
    profile_numeric_column,
)


def load_rides():
    """Read ride records from the raw JSON file."""

    with open(RAW_RIDES_FILE, "rb") as file:

        records = ijson.items(file, "item")

        df = pd.DataFrame.from_records(records)

    return df


def print_summary(title, results):
    """Display profiling results."""

    print("\n" + "=" * 75)
    print(title)
    print("=" * 75)

    for key, value in results.items():
        print(f"{key:<40} | {value}")


def profile_rides():
    """Profile ride data without modifying original records."""

    start_time = time.perf_counter()

    df = load_rides()

    original_df = df.copy(deep=True)

    # 1. Dataset structure

    structure = profile_structure(df)

    print_summary(
        "RIDE DATASET STRUCTURE",
        structure
    )

    print("\nFIRST FIVE RECORDS")
    print("-" * 75)
    print(df.head().to_string(index=False))

    print("\nLAST FIVE RECORDS")
    print("-" * 75)
    print(df.tail().to_string(index=False))

    # 2. Column verification

    expected_columns = {
        "ride_id",
        "customer_id",
        "driver_id",
        "requested_at",
        "status",
        "cancelled_by",
        "fare",
        "distance_km",
        "duration_min",
        "rating",
    }

    actual_columns = set(df.columns)

    missing_columns = expected_columns - actual_columns

    unexpected_columns = actual_columns - expected_columns

    print("\nCOLUMN VERIFICATION")
    print("-" * 75)

    print("Missing columns:", sorted(missing_columns))

    print("Unexpected columns:", sorted(unexpected_columns))

    if missing_columns:
        raise ValueError(
            f"Required columns missing: {missing_columns}"
        )

    # 3. Missing value profiling

    missing = profile_missing_values(df)

    print("\n" + "=" * 75)
    print("RIDE MISSING VALUE PROFILING")
    print("=" * 75)

    print(missing["summary"].to_string(index=False))

    print(
        "\nRows with missing information:",
        missing["rows_with_missing"]
    )

    print(
        "Rows without missing information:",
        missing["rows_without_missing"]
    )

    # 4. Duplicate profiling

    duplicates = profile_duplicates(
        df,
        "ride_id"
    )

    print_summary(
        "RIDE DUPLICATE PROFILING",
        duplicates
    )

    # 5. Identifier profiling

    identifier_rules = {
        "ride_id": (r"R[0-9]{7}", 8),
        "customer_id": (r"C[0-9]{6}", 7),
        "driver_id": (r"D[0-9]{5}", 6),
    }

    identifier_results = {}

    for column, (pattern, length) in identifier_rules.items():

        result = profile_identifier(
            df,
            column,
            pattern,
            length
        )

        identifier_results[column] = result

        print_summary(
            f"{column.upper()} PROFILING",
            result
        )

    # 6. Text and category profiling

    category_columns = [
        "status",
        "cancelled_by"
    ]

    category_results = {}

    for column in category_columns:

        text_result = profile_text_column(
            df,
            column
        )

        print_summary(
            f"{column.upper()} FORMAT PROFILING",
            text_result
        )

        category_result = profile_categories(
            df,
            column
        )

        category_results[column] = category_result

        print("\n" + "=" * 75)
        print(f"{column.upper()} DISTRIBUTION")
        print("=" * 75)

        print(
            "Distinct values before:",
            category_result["distinct_before"]
        )

        print(
            "Distinct values after:",
            category_result["distinct_after"]
        )

        print("-" * 75)

        for value, count in category_result["frequencies"].items():

            print(f"{value!r:<35} | {count:>10,}")

    # 7. Timestamp profiling

    timestamp_result = profile_date_column(
        df,
        "requested_at",
        date_format="%Y-%m-%dT%H:%M:%S"
    )

    print_summary(
        "RIDE REQUEST TIMESTAMP PROFILING",
        timestamp_result
    )

    # 8. Numeric profiling

    numeric_columns = [
        "fare",
        "distance_km",
        "duration_min",
        "rating",
    ]

    numeric_results = {}

    for column in numeric_columns:

        result = profile_numeric_column(
            df,
            column
        )

        numeric_results[column] = result

        print_summary(
            f"{column.upper()} NUMERIC PROFILING",
            result
        )

    # 9. Rating distribution

    print("\n" + "=" * 75)
    print("RATING DISTRIBUTION")
    print("=" * 75)

    rating_distribution = df["rating"].value_counts(
        dropna=False
    )

    print(rating_distribution.to_string())

    # 10. Ride status and cancellation relationship

    print("\n" + "=" * 75)
    print("RIDE STATUS AND CANCELLATION DISTRIBUTION")
    print("=" * 75)

    status = (
        df["status"]
        .astype("string")
        .str.strip()
        .str.lower()
        .replace("", pd.NA)
        .fillna("missing")
    )

    cancelled_by = (
        df["cancelled_by"]
        .astype("string")
        .str.strip()
        .str.lower()
        .replace("", pd.NA)
        .fillna("missing")
    )

    cancellation_distribution = pd.crosstab(
        status,
        cancelled_by,
        margins=True
    )

    print(cancellation_distribution.to_string())

    # 11. Numeric values by ride status

    print("\n" + "=" * 75)
    print("NUMERIC PROFILING BY RIDE STATUS")
    print("=" * 75)

    for column in numeric_columns:

        numeric = pd.to_numeric(
            df[column],
            errors="coerce"
        )

        distribution = numeric.groupby(status).agg(
            ["count", "min", "max", "mean"]
        )

        print(f"\n{column.upper()}")
        print("-" * 75)

        print(distribution.round(2).to_string())

    # 12. Final verification

    checks = {
        "Expected record count":
            len(df) == 500_000,

        "Expected columns":
            actual_columns == expected_columns,

        "Missing value accounting":
            missing["rows_with_missing"]
            + missing["rows_without_missing"]
            == len(df),

        "Duplicate ID accounting":
            duplicates["unique_ids"]
            + duplicates["extra_id_occurrences"]
            + duplicates["missing_id_rows"]
            == len(df),

        "All identifiers profiled":
            len(identifier_results) == 3,

        "All category columns profiled":
            len(category_results) == 2,

        "All numeric columns profiled":
            len(numeric_results) == 4,

        "Rating distribution accounting":
            rating_distribution.sum() == len(df),

        "Cancellation distribution accounting":
            cancellation_distribution.loc["All", "All"]
            == len(df),

        "Original DataFrame unchanged":
            df.equals(original_df),
    }

    print("\n" + "=" * 75)
    print("RIDE PROFILING VERIFICATION")
    print("=" * 75)

    for check, passed in checks.items():

        result = "PASS" if passed else "FAIL"

        print(f"{check:<50} | {result}")

    passed_checks = sum(checks.values())

    duration = time.perf_counter() - start_time

    print("-" * 75)

    print(f"Passed checks: {passed_checks}/{len(checks)}")

    print(f"Execution time: {duration:.4f} seconds")

    print("Status:", "PASSED" if all(checks.values()) else "FAILED")

    print("=" * 75)

    if not all(checks.values()):
        raise ValueError("Ride profiling verification failed")

    return {
        "structure": structure,
        "missing": missing,
        "duplicates": duplicates,
        "identifiers": identifier_results,
        "categories": category_results,
        "timestamp": timestamp_result,
        "numeric": numeric_results,
        "checks": checks,
    }


if __name__ == "__main__":
    profile_rides()