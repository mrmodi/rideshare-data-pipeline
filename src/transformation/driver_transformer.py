"""Transform and validate raw driver records."""

import time

import ijson
import pandas as pd

from src.config.settings import RAW_DRIVERS_FILE

from src.utils.logger import get_logger

from src.transformation.common_transformations import (
    remove_exact_duplicates,
    standardize_missing_values,
    clean_text,
    standardize_city,
    standardize_category,
    convert_datetime,
    add_date_features,
    validate_identifier,
    add_issue,
    split_records,
)


logger = get_logger(__name__)


# Standard vehicle type mapping

VEHICLE_MAPPING = {
    "suv": "SUV",
    "sedan": "Sedan",
    "bike": "Bike",
    "auto": "Auto",
    "hatchback": "Hatchback",
}


# 1. Load driver records

def load_drivers():
    """Read driver records from the raw JSON file."""

    with open(RAW_DRIVERS_FILE, "rb") as file:

        records = ijson.items(file, "item")

        df = pd.DataFrame.from_records(records)

    return df


# 2. Transform driver records

def transform_drivers(df):
    """Clean, transform and validate driver records."""

    start_time = time.perf_counter()

    logger.info("Driver transformation started")

    try:

        # 3. Verify required columns

        required_columns = {
            "driver_id",
            "name",
            "city",
            "vehicle_type",
            "join_date",
        }

        missing_columns = required_columns - set(df.columns)

        if missing_columns:

            raise ValueError(
                f"Missing driver columns: {sorted(missing_columns)}"
            )

        if df.empty:

            raise ValueError(
                "Driver dataset contains no records"
            )

        # 4. Store original record count

        raw_count = len(df)

        logger.info(
            "Raw driver records: %s",
            raw_count
        )

        # 5. Remove exact duplicates

        drivers, duplicate_count = remove_exact_duplicates(df)

        deduplicated_count = len(drivers)

        logger.info(
            "Driver duplicates removed: %s",
            duplicate_count
        )

        # 6. Identify missing values before replacement

        missing_city = standardize_missing_values(drivers["city"]).isna()

        missing_vehicle = standardize_missing_values(drivers["vehicle_type"]).isna()

        missing_city_count = int(missing_city.sum())

        missing_vehicle_count = int(missing_vehicle.sum())

        # 7. Clean driver IDs

        drivers["driver_id"] = clean_text(drivers["driver_id"])

        # 8. Clean driver names

        drivers["name"] = clean_text(drivers["name"])

        # 9. Standardize cities

        drivers["city"] = standardize_city(
            drivers["city"],
            fill_value="Unknown"
        )

        # 10. Standardize vehicle types

        drivers["vehicle_type"] = standardize_category(
            drivers["vehicle_type"],
            VEHICLE_MAPPING,
            fill_value="Unknown"
        )

        # 11. Convert join dates

        drivers["join_date"] = convert_datetime(
            drivers["join_date"],
            "%Y-%m-%d"
        )

        # 12. Create derived date columns

        drivers = add_date_features(
            drivers,
            date_column="join_date",
            prefix="join"
        )

        # 13. Create empty rejection and warning Series

        rejection_reasons = pd.Series(
            "",
            index=drivers.index,
            dtype="string"
        )

        warning_reasons = pd.Series(
            "",
            index=drivers.index,
            dtype="string"
        )

        # 14. Validate missing driver IDs

        rejection_reasons = add_issue(
            rejection_reasons,
            drivers["driver_id"].isna(),
            "Missing driver ID"
        )

        # 15. Validate driver ID format

        valid_ids = validate_identifier(
            drivers["driver_id"],
            r"D[0-9]{5}"
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            drivers["driver_id"].notna() & ~valid_ids,
            "Invalid driver ID format"
        )

        # 16. Identify repeated driver IDs

        conflicting_ids = (
            drivers["driver_id"].notna()
            & drivers["driver_id"].duplicated(keep=False)
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            conflicting_ids,
            "Repeated driver ID after deduplication"
        )

        # 17. Validate driver names

        rejection_reasons = add_issue(
            rejection_reasons,
            drivers["name"].isna(),
            "Missing driver name"
        )

        # 18. Validate join dates

        rejection_reasons = add_issue(
            rejection_reasons,
            drivers["join_date"].isna(),
            "Missing or invalid join date"
        )

        # 19. Validate future join dates

        today = pd.Timestamp.today().normalize()

        rejection_reasons = add_issue(
            rejection_reasons,
            drivers["join_date"] > today,
            "Future join date"
        )

        # 20. Validate vehicle type

        allowed_vehicles = set(VEHICLE_MAPPING.values())

        allowed_vehicles.add("Unknown")

        invalid_vehicle = (~drivers["vehicle_type"].isin(allowed_vehicles))

        rejection_reasons = add_issue(
            rejection_reasons,
            invalid_vehicle,
            "Unsupported vehicle type"
        )

        # 21. Record missing city warning

        warning_reasons = add_issue(
            warning_reasons,
            missing_city,
            "Missing city replaced with Unknown"
        )

        # 22. Record missing vehicle warning

        warning_reasons = add_issue(
            warning_reasons,
            missing_vehicle,
            "Missing vehicle type replaced with Unknown"
        )

        # 23. Separate accepted and quarantined drivers

        accepted, quarantined = split_records(
            drivers,
            rejection_reasons,
            warning_reasons
        )

        # 24. Calculate transformation statistics

        accepted_count = len(accepted)

        quarantined_count = len(quarantined)

        warning_count = int(
            accepted["has_warning"].sum()
        )

        # 25. Verify record accounting

        if (
            duplicate_count
            + accepted_count
            + quarantined_count
            != raw_count
        ):

            raise ValueError(
                "Driver record accounting failed"
            )

        # 26. Verify accepted driver uniqueness

        if not accepted["driver_id"].is_unique:

            raise ValueError(
                "Duplicate driver IDs found in accepted records"
            )

        # 27. Calculate execution duration

        duration = time.perf_counter() - start_time

        # 28. Create transformation summary

        summary = {
            "raw_records": raw_count,
            "duplicates_removed": duplicate_count,
            "records_after_deduplication": deduplicated_count,
            "missing_cities_replaced": missing_city_count,
            "missing_vehicles_replaced": missing_vehicle_count,
            "accepted_records": accepted_count,
            "quarantined_records": quarantined_count,
            "accepted_with_warnings": warning_count,
            "distinct_cities": int(
                accepted["city"].nunique()
            ),
            "distinct_vehicle_types": int(
                accepted["vehicle_type"].nunique()
            ),
            "execution_time": round(duration, 4),
        }

        logger.info(
            "Driver transformation completed | "
            "Accepted: %s | Quarantined: %s | "
            "Duplicates: %s | Warnings: %s | "
            "Duration: %.4f seconds",
            accepted_count,
            quarantined_count,
            duplicate_count,
            warning_count,
            duration
        )

        # 29. Return transformed records

        return {
            "accepted": accepted,
            "quarantined": quarantined,
            "summary": summary,
        }

    except Exception:

        logger.exception(
            "Driver transformation failed"
        )

        raise


# 30. Execute driver transformation independently

def main():

    df = load_drivers()

    original_df = df.copy(deep=True)

    result = transform_drivers(df)

    accepted = result["accepted"]

    quarantined = result["quarantined"]

    summary = result["summary"]

    print("\n" + "=" * 75)
    print("DRIVER TRANSFORMATION SUMMARY")
    print("=" * 75)

    for key, value in summary.items():

        print(f"{key:<45} | {value}")

    print("\n" + "=" * 75)
    print("FIRST FIVE ACCEPTED DRIVERS")
    print("=" * 75)

    print(accepted.head().to_string(index=False))

    print("\n" + "=" * 75)
    print("DRIVERS WITH WARNINGS")
    print("=" * 75)

    warning_samples = accepted.loc[
        accepted["has_warning"]
    ].head(10)

    if warning_samples.empty:

        print("No warnings found")

    else:

        print(warning_samples.to_string(index=False))

    print("\n" + "=" * 75)
    print("QUARANTINED DRIVERS")
    print("=" * 75)

    if quarantined.empty:

        print("No quarantined drivers")

    else:

        print(quarantined.head().to_string(index=False))

    print("\n" + "=" * 75)
    print("STANDARDIZED CITY DISTRIBUTION")
    print("=" * 75)

    print(
        accepted["city"]
        .value_counts(dropna=False)
        .to_string()
    )

    print("\n" + "=" * 75)
    print("STANDARDIZED VEHICLE TYPE DISTRIBUTION")
    print("=" * 75)

    print(
        accepted["vehicle_type"]
        .value_counts(dropna=False)
        .to_string()
    )

    print("\n" + "=" * 75)
    print("TRANSFORMED DATA TYPES")
    print("=" * 75)

    print(accepted.dtypes)

    # 31. Final verification

    expected_vehicles = {
        "SUV",
        "Sedan",
        "Bike",
        "Auto",
        "Hatchback",
        "Unknown",
    }

    checks = {

        "Expected raw record count":
            summary["raw_records"] == 10_000,

        "Expected duplicate removal":
            summary["duplicates_removed"] == 0,

        "Expected deduplicated records":
            summary["records_after_deduplication"] == 10_000,

        "Expected accepted records":
            len(accepted) == 10_000,

        "No unexpected quarantined records":
            len(quarantined) == 0,

        "Unique driver IDs":
            accepted["driver_id"].is_unique,

        "Valid driver ID formats":
            validate_identifier(
                accepted["driver_id"],
                r"D[0-9]{5}"
            ).all(),

        "No missing driver IDs":
            accepted["driver_id"].notna().all(),

        "No missing driver names":
            accepted["name"].notna().all(),

        "No missing cities":
            accepted["city"].notna().all(),

        "No missing vehicle types":
            accepted["vehicle_type"].notna().all(),

        "No missing join dates":
            accepted["join_date"].notna().all(),

        "Join date converted":
            pd.api.types.is_datetime64_any_dtype(
                accepted["join_date"]
            ),

        "No future join dates":
            (
                accepted["join_date"]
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

        "Correct city categories including Unknown":
            accepted["city"].nunique() == 7,

        "Correct vehicle categories":
            set(accepted["vehicle_type"].unique())
            == expected_vehicles,

        "SUV capitalization preserved":
            accepted["vehicle_type"].eq("SUV").any(),

        "No incorrect Suv capitalization":
            not accepted["vehicle_type"].eq("Suv").any(),

        "Missing city replacement count":
            summary["missing_cities_replaced"] == 83,

        "Missing vehicle replacement count":
            summary["missing_vehicles_replaced"] == 79,

        "Unknown city accounting":
            accepted["city"].eq("Unknown").sum() == 83,

        "Unknown vehicle accounting":
            accepted["vehicle_type"].eq("Unknown").sum() == 79,

        "Expected warning count":
            summary["accepted_with_warnings"] == 162,

        "Warning flags correctly assigned":
            accepted["has_warning"].eq(
                accepted["city"].eq("Unknown")
                | accepted["vehicle_type"].eq("Unknown")
            ).all(),

        "Join year correctly derived":
            accepted["join_year"].eq(
                accepted["join_date"].dt.year
            ).all(),

        "Join month correctly derived":
            accepted["join_month"].eq(
                accepted["join_date"].dt.month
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
    print("DRIVER TRANSFORMATION VERIFICATION")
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
            "Driver transformation verification failed"
        )


if __name__ == "__main__":
    main()