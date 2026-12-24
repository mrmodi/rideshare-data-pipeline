"""Profile raw payment data before transformation."""

import time

import ijson
import pandas as pd

from src.config.settings import RAW_PAYMENTS_FILE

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


def load_payments():
    """Read payment records from raw JSON."""

    with open(RAW_PAYMENTS_FILE, "rb") as file:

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


def profile_payments():
    """Profile payment data without modifying raw records."""

    start_time = time.perf_counter()

    df = load_payments()

    original_df = df.copy(deep=True)

    # 1. Dataset structure

    structure = profile_structure(df)

    print_summary(
        "PAYMENT DATASET STRUCTURE",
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
        "payment_id",
        "ride_id",
        "amount",
        "method",
        "status",
        "paid_at",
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
    print("PAYMENT MISSING VALUE PROFILING")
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
        "payment_id"
    )

    print_summary(
        "PAYMENT DUPLICATE PROFILING",
        duplicates
    )

    # 5. Identifier profiling

    identifier_rules = {
        "payment_id": (r"P[0-9]{7}", 8),
        "ride_id": (r"R[0-9]{7}", 8),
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

    # 6. Payment method and status profiling

    category_columns = ["method", "status"]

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

    # 7. Payment timestamp profiling

    timestamp_result = profile_date_column(
        df,
        "paid_at",
        date_format="%Y-%m-%dT%H:%M:%S"
    )

    print_summary(
        "PAYMENT TIMESTAMP PROFILING",
        timestamp_result
    )

    # 8. Payment amount profiling

    amount_result = profile_numeric_column(
        df,
        "amount"
    )

    print_summary(
        "PAYMENT AMOUNT PROFILING",
        amount_result
    )

    # 9. Temporary standardized columns

    status = (
        df["status"]
        .astype("string")
        .str.strip()
        .str.lower()
        .replace("", pd.NA)
        .fillna("missing")
    )

    method = (
        df["method"]
        .astype("string")
        .str.strip()
        .str.lower()
        .replace("", pd.NA)
        .fillna("missing")
    )

    amount = pd.to_numeric(
        df["amount"],
        errors="coerce"
    )

    # 10. Payment method and status relationship

    print("\n" + "=" * 75)
    print("PAYMENT METHOD AND STATUS DISTRIBUTION")
    print("=" * 75)

    payment_distribution = pd.crosstab(
        method,
        status,
        margins=True
    )

    print(payment_distribution.to_string())

    # 11. Payment amount by status

    print("\n" + "=" * 75)
    print("PAYMENT AMOUNT BY STATUS")
    print("=" * 75)

    amount_distribution = amount.groupby(status).agg(
        ["count", "min", "max", "mean", "sum"]
    )

    print(amount_distribution.round(2).to_string())

    # 12. Multiple payment attempts per ride

    print("\n" + "=" * 75)
    print("PAYMENT ATTEMPTS PER RIDE")
    print("=" * 75)

    distinct_payments = df.drop_duplicates()

    attempts_per_ride = (
        distinct_payments
        .groupby("ride_id")["payment_id"]
        .nunique()
    )

    print("Unique ride IDs:", len(attempts_per_ride))

    print(
        "Rides with one payment attempt:",
        int((attempts_per_ride == 1).sum())
    )

    print(
        "Rides with multiple payment attempts:",
        int((attempts_per_ride > 1).sum())
    )

    print(
        "Maximum payment attempts:",
        attempts_per_ride.max()
    )

    print("\nPAYMENT ATTEMPT DISTRIBUTION")
    print("-" * 75)

    print(
        attempts_per_ride
        .value_counts()
        .sort_index()
        .to_string()
    )

    # 13. Multiple successful payments per ride

    successful_payments = df.loc[
        status.eq("success")
    ]

    successful_per_ride = (
        successful_payments
        .groupby("ride_id")["payment_id"]
        .nunique()
    )

    multiple_success = successful_per_ride[
        successful_per_ride > 1
    ]

    print("\nMULTIPLE SUCCESSFUL PAYMENTS")
    print("-" * 75)

    print(
        "Rides with multiple successful payments:",
        len(multiple_success)
    )

    if not multiple_success.empty:

        sample_ids = multiple_success.head(5).index

        samples = successful_payments[
            successful_payments["ride_id"].isin(sample_ids)
        ]

        print(
            samples.sort_values("ride_id")
            .head(15)
            .to_string(index=False)
        )

    # 14. Final verification

    checks = {
        "Expected record count":
            len(df) == 440_000,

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

        "All identifier columns profiled":
            len(identifier_results) == 2,

        "All category columns profiled":
            len(category_results) == 2,

        "Payment distribution accounting":
            payment_distribution.loc["All", "All"]
            == len(df),

        "Original DataFrame unchanged":
            df.equals(original_df),
    }

    print("\n" + "=" * 75)
    print("PAYMENT PROFILING VERIFICATION")
    print("=" * 75)

    for check, passed in checks.items():

        result = "PASS" if passed else "FAIL"

        print(f"{check:<50} | {result}")

    passed_checks = sum(checks.values())

    duration = time.perf_counter() - start_time

    print("-" * 75)

    print(f"Passed checks: {passed_checks}/{len(checks)}")

    print(f"Execution time: {duration:.4f} seconds")

    print(
        "Status:",
        "PASSED" if all(checks.values()) else "FAILED"
    )

    print("=" * 75)

    if not all(checks.values()):
        raise ValueError("Payment profiling verification failed")

    return {
        "structure": structure,
        "missing": missing,
        "duplicates": duplicates,
        "identifiers": identifier_results,
        "categories": category_results,
        "timestamp": timestamp_result,
        "amount": amount_result,
        "checks": checks,
    }


if __name__ == "__main__":
    profile_payments()