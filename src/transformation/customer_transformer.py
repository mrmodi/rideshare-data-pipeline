"""Transform and validate raw customer records."""

import time

import pandas as pd

from src.config.settings import (
    RAW_CUSTOMERS_FILE,
    DEFAULT_ENCODING,
)

from src.utils.logger import get_logger

from src.transformation.common_transformations import (
    remove_exact_duplicates,
    standardize_missing_values,
    clean_text,
    standardize_city,
    convert_datetime,
    add_date_features,
    validate_identifier,
    add_issue,
    split_records,
)


logger = get_logger(__name__)


# 1. Load raw customers

def load_customers():
    """Read customer records from the raw CSV file."""

    return pd.read_csv(
        RAW_CUSTOMERS_FILE,
        encoding=DEFAULT_ENCODING,
        dtype="string",
        keep_default_na=False
    )


# 2. Transform customer records

def transform_customers(df):
    """Clean, transform and validate customer records."""

    start_time = time.perf_counter()

    logger.info("Customer transformation started")

    try:

        # 3. Verify required columns

        required_columns = {
            "customer_id",
            "name",
            "city",
            "signup_date",
        }

        missing_columns = required_columns - set(df.columns)

        if missing_columns:

            raise ValueError(
                f"Missing customer columns: {sorted(missing_columns)}"
            )

        if df.empty:

            raise ValueError(
                "Customer dataset contains no records"
            )

        # 4. Store original record count

        raw_count = len(df)

        logger.info(
            "Raw customer records: %s",
            raw_count
        )

        # 5. Remove exact duplicates

        customers, duplicate_count = remove_exact_duplicates(df)

        deduplicated_count = len(customers)

        logger.info(
            "Customer duplicates removed: %s",
            duplicate_count
        )

        # 6. Identify missing cities before replacement

        missing_city = standardize_missing_values(customers["city"]).isna()

        missing_city_count = int(missing_city.sum())

        # 7. Clean customer IDs

        customers["customer_id"] = clean_text(customers["customer_id"])

        # 8. Clean customer names

        customers["name"] = clean_text(customers["name"])

        # 9. Standardize cities

        customers["city"] = standardize_city(customers["city"],fill_value="Unknown")

        # 10. Convert signup dates

        customers["signup_date"] = convert_datetime(customers["signup_date"],"%Y-%m-%d")

        # 11. Create derived date columns

        customers = add_date_features(
            customers,
            date_column="signup_date",
            prefix="signup"
        )

        # 12. Create empty rejection and warning Series

        rejection_reasons = pd.Series(
            "",
            index=customers.index,
            dtype="string"
        )

        warning_reasons = pd.Series(
            "",
            index=customers.index,
            dtype="string"
        )

        # 13. Validate missing customer IDs

        rejection_reasons = add_issue(
            rejection_reasons,
            customers["customer_id"].isna(),
            "Missing customer ID"
        )

        # 14. Validate customer ID format

        valid_ids = validate_identifier(
            customers["customer_id"],
            r"C[0-9]{6}"
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            customers["customer_id"].notna() & ~valid_ids,
            "Invalid customer ID format"
        )

        # 15. Identify conflicting customer IDs

        conflicting_ids = (
            customers["customer_id"].notna()
            & customers["customer_id"].duplicated(keep=False)
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            conflicting_ids,
            "Repeated customer ID after deduplication"
        )

        # 16. Validate customer names

        rejection_reasons = add_issue(
            rejection_reasons,
            customers["name"].isna(),
            "Missing customer name"
        )

        # 17. Validate signup dates

        rejection_reasons = add_issue(
            rejection_reasons,
            customers["signup_date"].isna(),
            "Missing or invalid signup date"
        )

        # 18. Validate future signup dates

        today = pd.Timestamp.today().normalize()

        rejection_reasons = add_issue(
            rejection_reasons,
            customers["signup_date"] > today,
            "Future signup date"
        )

        # 19. Record missing city replacement as a warning

        warning_reasons = add_issue(
            warning_reasons,
            missing_city,
            "Missing city replaced with Unknown"
        )

        # 20. Separate accepted and quarantined customers

        accepted, quarantined = split_records(
            customers,
            rejection_reasons,
            warning_reasons
        )

        # 21. Calculate transformation statistics

        accepted_count = len(accepted)

        quarantined_count = len(quarantined)

        warning_count = int(
            accepted["has_warning"].sum()
        )

        # 22. Verify record accounting

        if (
            duplicate_count
            + accepted_count
            + quarantined_count
            != raw_count
        ):

            raise ValueError(
                "Customer record accounting failed"
            )

        # 23. Verify accepted customer uniqueness

        if not accepted["customer_id"].is_unique:

            raise ValueError(
                "Duplicate customer IDs found in accepted records"
            )

        # 24. Calculate execution time

        duration = time.perf_counter() - start_time

        # 25. Create transformation summary

        summary = {
            "raw_records": raw_count,
            "duplicates_removed": duplicate_count,
            "records_after_deduplication": deduplicated_count,
            "missing_cities_replaced": missing_city_count,
            "accepted_records": accepted_count,
            "quarantined_records": quarantined_count,
            "accepted_with_warnings": warning_count,
            "distinct_cities": int(accepted["city"].nunique()),
            "execution_time": round(duration, 4),
        }

        logger.info(
            "Customer transformation completed | "
            "Accepted: %s | Quarantined: %s | "
            "Duplicates: %s | Warnings: %s | "
            "Duration: %.4f seconds",
            accepted_count,
            quarantined_count,
            duplicate_count,
            warning_count,
            duration
        )

        # 26. Return transformation results

        return {
            "accepted": accepted,
            "quarantined": quarantined,
            "summary": summary,
        }

    except Exception:

        logger.exception(
            "Customer transformation failed"
        )

        raise


# 27. Execute customer transformation independently

def main():

    df = load_customers()

    original_df = df.copy(deep=True)

    result = transform_customers(df)

    accepted = result["accepted"]

    quarantined = result["quarantined"]

    summary = result["summary"]

    print("\n" + "=" * 75)
    print("CUSTOMER TRANSFORMATION SUMMARY")
    print("=" * 75)

    for key, value in summary.items():

        print(f"{key:<45} | {value}")

    print("\n" + "=" * 75)
    print("FIRST FIVE ACCEPTED CUSTOMERS")
    print("=" * 75)

    print(
        accepted.head().to_string(index=False)
    )

    print("\n" + "=" * 75)
    print("CUSTOMERS WITH WARNINGS")
    print("=" * 75)

    warning_samples = accepted.loc[
        accepted["has_warning"]
    ].head()

    if warning_samples.empty:

        print("No warnings found")

    else:

        print(warning_samples.to_string(index=False))

    print("\n" + "=" * 75)
    print("QUARANTINED CUSTOMERS")
    print("=" * 75)

    if quarantined.empty:

        print("No quarantined customers")

    else:

        print(
            quarantined.head().to_string(index=False)
        )

    print("\n" + "=" * 75)
    print("STANDARDIZED CITY DISTRIBUTION")
    print("=" * 75)

    print(
        accepted["city"]
        .value_counts(dropna=False)
        .to_string()
    )

    print("\n" + "=" * 75)
    print("TRANSFORMED DATA TYPES")
    print("=" * 75)

    print(accepted.dtypes)

    # 28. Final verification

    checks = {

        "Expected raw record count":
            summary["raw_records"] == 50_000,

        "Expected duplicate removal":
            summary["duplicates_removed"] == 1_000,

        "Expected deduplicated records":
            summary["records_after_deduplication"] == 49_000,

        "Expected accepted records":
            len(accepted) == 49_000,

        "No unexpected quarantined records":
            len(quarantined) == 0,

        "Unique customer IDs":
            accepted["customer_id"].is_unique,

        "Valid customer ID formats":
            validate_identifier(
                accepted["customer_id"],
                r"C[0-9]{6}"
            ).all(),

        "No missing customer IDs":
            accepted["customer_id"].notna().all(),

        "No missing customer names":
            accepted["name"].notna().all(),

        "No missing cities":
            accepted["city"].notna().all(),

        "No missing signup dates":
            accepted["signup_date"].notna().all(),

        "Signup date converted":
            pd.api.types.is_datetime64_any_dtype(
                accepted["signup_date"]
            ),

        "No future signup dates":
            (
                accepted["signup_date"]
                <= pd.Timestamp.today().normalize()
            ).all(),

        "No surrounding city whitespace":
            accepted["city"].eq(
                accepted["city"].str.strip()
            ).all(),

        "City capitalization standardized":
            accepted["city"].eq(
                accepted["city"].str.title()
            ).all(),

        "Expected city categories including Unknown":
            accepted["city"].nunique() == 7,

        "Missing city replacement accounting":
            accepted["city"].eq("Unknown").sum()
            == summary["missing_cities_replaced"],

        "Warning accounting":
            accepted["has_warning"].sum()
            == summary["missing_cities_replaced"],

        "Signup year correctly derived":
            accepted["signup_year"].eq(
                accepted["signup_date"].dt.year
            ).all(),

        "Signup month correctly derived":
            accepted["signup_month"].eq(
                accepted["signup_date"].dt.month
            ).all(),

        "No rejection reasons in accepted records":
            accepted["rejection_reason"].eq("").all(),

        "Record accounting valid":
            (
                summary["duplicates_removed"]
                + len(accepted)
                + len(quarantined)
                == len(df)
            ),

        "Original DataFrame unchanged":
            df.equals(original_df),
    }

    print("\n" + "=" * 75)
    print("CUSTOMER TRANSFORMATION VERIFICATION")
    print("=" * 75)

    for name, passed in checks.items():

        status = "PASS" if passed else "FAIL"

        print(f"{name:<55} | {status}")

    passed_count = sum(checks.values())

    print("-" * 75)

    print(f"Passed checks: {passed_count}/{len(checks)}")

    print(f"Failed checks: {len(checks) - passed_count}")

    print(
        "Status:",
        "PASSED" if all(checks.values()) else "FAILED"
    )

    print("Raw source file modified: No")

    print("=" * 75)

    if not all(checks.values()):

        raise ValueError(
            "Customer transformation verification failed"
        )


if __name__ == "__main__":
    main()