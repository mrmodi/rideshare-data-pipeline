"""Transform and validate raw ride records."""

import time

import ijson
import pandas as pd

from src.config.settings import (
    RAW_RIDES_FILE,
    RAW_PAYMENTS_FILE,
)

from src.utils.logger import get_logger

from src.transformation.customer_transformer import (
    load_customers,
    transform_customers,
)

from src.transformation.driver_transformer import (
    load_drivers,
    transform_drivers,
)

from src.transformation.common_transformations import (
    remove_exact_duplicates,
    clean_text,
    standardize_category,
    convert_datetime,
    convert_numeric,
    convert_currency,
    add_date_features,
    validate_identifier,
    add_issue,
    split_records,
)


logger = get_logger(__name__)


# Ride status mapping

RIDE_STATUS_MAPPING = {
    "completed": "Completed",
    "cancelled": "Cancelled",
}


# Cancellation actor mapping

CANCELLATION_MAPPING = {
    "customer": "Customer",
    "driver": "Driver",
}


# Duration warning thresholds

LONG_RIDE_MINUTES = 120
EXTREME_RIDE_MINUTES = 240


# 1. Load ride records

def load_rides():
    """Read ride records from raw JSON."""

    with open(RAW_RIDES_FILE, "rb") as file:

        records = ijson.items(file, "item")

        df = pd.DataFrame.from_records(records)

    return df


# 2. Load payment references

def load_payment_references():
    """Read only ride IDs from payment records."""

    with open(RAW_PAYMENTS_FILE, "rb") as file:

        records = ijson.items(file, "item")

        ride_ids = [
            record.get("ride_id")
            for record in records
        ]

    return pd.DataFrame({
        "ride_id": ride_ids
    })


# 3. Transform ride records

def transform_rides(df, customers, drivers, payments):

    """Clean rides and validate business relationships."""

    start_time = time.perf_counter()

    logger.info("Ride transformation started")

    try:

        # 4. Verify required ride columns

        required_columns = {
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

        missing_columns = required_columns - set(df.columns)

        if missing_columns:

            raise ValueError(
                f"Missing ride columns: {sorted(missing_columns)}"
            )

        if df.empty:

            raise ValueError(
                "Ride dataset contains no records"
            )

        # 5. Verify lookup datasets

        if customers.empty or drivers.empty:

            raise ValueError(
                "Customer or driver lookup dataset is empty"
            )

        if not customers["customer_id"].is_unique:

            raise ValueError(
                "Customer lookup IDs must be unique"
            )

        if not drivers["driver_id"].is_unique:

            raise ValueError(
                "Driver lookup IDs must be unique"
            )

        # 6. Store original record count

        raw_count = len(df)

        logger.info(
            "Raw ride records: %s",
            raw_count
        )

        # 7. Remove exact duplicates

        rides, duplicate_count = remove_exact_duplicates(df)

        deduplicated_count = len(rides)

        logger.info(
            "Ride duplicates removed: %s",
            duplicate_count
        )

        # 8. Clean identifiers

        id_columns = [
            "ride_id",
            "customer_id",
            "driver_id",
        ]

        for column in id_columns:

            rides[column] = clean_text(rides[column])

        # 9. Standardize ride status

        rides["status"] = standardize_category(
            rides["status"],
            RIDE_STATUS_MAPPING
        )

        # 10. Standardize cancellation actor

        rides["cancelled_by"] = standardize_category(
            rides["cancelled_by"],
            CANCELLATION_MAPPING
        )

        # 11. Convert ride timestamp

        rides["requested_at"] = convert_datetime(
            rides["requested_at"],
            "%Y-%m-%dT%H:%M:%S"
        )

        # 12. Convert fare into Decimal

        rides["fare"] = convert_currency(
            rides["fare"]
        )

        # 13. Convert numeric columns

        numeric_columns = [
            "distance_km",
            "duration_min",
            "rating",
        ]

        for column in numeric_columns:

            rides[column] = convert_numeric(
                rides[column]
            )

        # 14. Create derived date columns

        rides = add_date_features(
            rides,
            date_column="requested_at",
            prefix="ride",
            include_hour=True,
            include_date=True
        )

        # 15. Create ride status indicators

        rides["is_completed"] = (
            rides["status"]
            .eq("Completed")
            .fillna(False)
        )

        rides["is_cancelled"] = (
            rides["status"]
            .eq("Cancelled")
            .fillna(False)
        )

        completed = rides["is_completed"]

        cancelled = rides["is_cancelled"]

        logger.info(
            "Ride cleaning and type conversion completed"
        )

        # 16. Create rejection and warning Series

        rejection_reasons = pd.Series(
            "",
            index=rides.index,
            dtype="string"
        )

        warning_reasons = pd.Series(
            "",
            index=rides.index,
            dtype="string"
        )

        # 17. Validate ride identifiers

        valid_ride_ids = validate_identifier(
            rides["ride_id"],
            r"R[0-9]{7}"
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            ~valid_ride_ids,
            "Missing or invalid ride ID"
        )

        # 18. Validate repeated ride IDs

        repeated_ride_ids = (
            rides["ride_id"].notna()
            & rides["ride_id"].duplicated(keep=False)
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            repeated_ride_ids,
            "Repeated ride ID after deduplication"
        )

        # 19. Validate customer references

        missing_customer = (
            ~rides["customer_id"].isin(
                customers["customer_id"]
            )
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            missing_customer,
            "Customer reference not found"
        )

        # 20. Validate driver references

        missing_driver = (
            ~rides["driver_id"].isin(
                drivers["driver_id"]
            )
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            missing_driver,
            "Driver reference not found"
        )

        # 21. Validate ride timestamp

        rejection_reasons = add_issue(
            rejection_reasons,
            rides["requested_at"].isna(),
            "Missing or invalid ride timestamp"
        )

        # 22. Validate ride status

        allowed_statuses = set(
            RIDE_STATUS_MAPPING.values()
        )

        invalid_status = (
            ~rides["status"].isin(allowed_statuses)
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            invalid_status,
            "Missing or unsupported ride status"
        )

        # 23. Validate negative distance

        negative_distance = rides["distance_km"] < 0

        rejection_reasons = add_issue(
            rejection_reasons,
            negative_distance,
            "Negative ride distance"
        )

        # 24. Validate nonpositive duration

        invalid_duration = rides["duration_min"] <= 0

        rejection_reasons = add_issue(
            rejection_reasons,
            invalid_duration,
            "Invalid ride duration"
        )

        # 25. Validate rating

        invalid_rating = (
            rides["rating"].notna()
            & ~rides["rating"].between(1, 5)
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            invalid_rating,
            "Rating outside allowed range"
        )

        # 26. Validate completed ride fare

        missing_fare = (
            completed
            & rides["fare"].isna()
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            missing_fare,
            "Missing completed ride fare"
        )

        nonpositive_fare = (
            completed
            & rides["fare"].map(
                lambda value: (
                    value <= 0
                    if pd.notna(value)
                    else False
                )
            )
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            nonpositive_fare,
            "Nonpositive completed ride fare"
        )

        # 27. Validate completed ride duration

        missing_duration = (
            completed
            & rides["duration_min"].isna()
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            missing_duration,
            "Missing completed ride duration"
        )

        logger.info(
            "Ride rejection rules evaluated"
        )

        # 28. Identify missing completed ride distances

        missing_distance = (
            completed
            & rides["distance_km"].isna()
        )

        warning_reasons = add_issue(
            warning_reasons,
            missing_distance,
            "Completed ride missing distance"
        )

        # 29. Identify long rides

        long_duration = (
            completed
            & (rides["duration_min"] > LONG_RIDE_MINUTES)
            & (rides["duration_min"] <= EXTREME_RIDE_MINUTES)
        )

        warning_reasons = add_issue(
            warning_reasons,
            long_duration,
            "Long ride duration"
        )

        # 30. Identify extreme ride durations

        extreme_duration = (
            completed
            & (rides["duration_min"] > EXTREME_RIDE_MINUTES)
        )

        warning_reasons = add_issue(
            warning_reasons,
            extreme_duration,
            "Extreme ride duration"
        )

        # 31. Create customer signup date lookup

        customer_signup_lookup = (
            customers
            .set_index("customer_id")["signup_date"]
        )

        customer_signup_dates = (
            rides["customer_id"]
            .map(customer_signup_lookup)
        )

        # 32. Check ride before customer signup

        ride_before_signup = (
            customer_signup_dates.notna()
            & (rides["ride_date"] < customer_signup_dates)
        )

        warning_reasons = add_issue(
            warning_reasons,
            ride_before_signup,
            "Ride before customer signup"
        )

        # 33. Create driver joining date lookup

        driver_join_lookup = (
            drivers
            .set_index("driver_id")["join_date"]
        )

        driver_join_dates = (
            rides["driver_id"]
            .map(driver_join_lookup)
        )

        # 34. Check ride before driver joining

        ride_before_join = (
            driver_join_dates.notna()
            & (rides["ride_date"] < driver_join_dates)
        )

        warning_reasons = add_issue(
            warning_reasons,
            ride_before_join,
            "Ride before driver joining"
        )

        # 35. Identify available payment references

        payment_ride_ids = clean_text(
            payments["ride_id"]
        ).dropna()

        has_payment_attempt = rides["ride_id"].isin(
            payment_ride_ids
        )

        # 36. Completed rides without payment attempts

        completed_without_payment = (
            completed
            & ~has_payment_attempt
        )

        warning_reasons = add_issue(
            warning_reasons,
            completed_without_payment,
            "Completed ride without payment attempt"
        )

        # 37. Cancelled rides with payment attempts

        cancelled_with_payment = (
            cancelled
            & has_payment_attempt
        )

        warning_reasons = add_issue(
            warning_reasons,
            cancelled_with_payment,
            "Cancelled ride with payment attempt"
        )

        logger.info(
            "Ride warning and relationship rules evaluated"
        )

        # 38. Separate accepted and quarantined records

        accepted, quarantined = split_records(
            rides,
            rejection_reasons,
            warning_reasons
        )

        # 39. Calculate transformation statistics

        accepted_count = len(accepted)

        quarantined_count = len(quarantined)

        warning_count = int(
            accepted["has_warning"].sum()
        )

        # 40. Verify record accounting

        if (
            duplicate_count
            + accepted_count
            + quarantined_count
            != raw_count
        ):

            raise ValueError(
                "Ride record accounting failed"
            )

        if not accepted["ride_id"].is_unique:

            raise ValueError(
                "Duplicate ride IDs found in accepted records"
            )

        duration = time.perf_counter() - start_time

        # 41. Create transformation summary

        summary = {
            "raw_records": raw_count,
            "duplicates_removed": duplicate_count,
            "records_after_deduplication": deduplicated_count,
            "accepted_records": accepted_count,
            "quarantined_records": quarantined_count,
            "accepted_with_warnings": warning_count,
            "completed_rides": int(completed.sum()),
            "cancelled_rides": int(cancelled.sum()),
            "missing_customer_references": int(
                missing_customer.sum()
            ),
            "missing_driver_references": int(
                missing_driver.sum()
            ),
            "negative_distances": int(
                negative_distance.sum()
            ),
            "missing_completed_distances": int(
                missing_distance.sum()
            ),
            "long_durations": int(
                long_duration.sum()
            ),
            "extreme_durations": int(
                extreme_duration.sum()
            ),
            "rides_before_customer_signup": int(
                ride_before_signup.sum()
            ),
            "rides_before_driver_joining": int(
                ride_before_join.sum()
            ),
            "completed_without_payment": int(
                completed_without_payment.sum()
            ),
            "cancelled_with_payment": int(
                cancelled_with_payment.sum()
            ),
            "execution_time": round(duration, 4),
        }

        logger.info(
            "Ride transformation completed | "
            "Accepted: %s | Quarantined: %s | "
            "Duplicates: %s | Warnings: %s | "
            "Duration: %.4f seconds",
            accepted_count,
            quarantined_count,
            duplicate_count,
            warning_count,
            duration
        )

        return {
            "accepted": accepted,
            "quarantined": quarantined,
            "summary": summary,
        }

    except Exception:

        logger.exception(
            "Ride transformation failed"
        )

        raise


# 42. Execute ride transformation independently

def main():

    # Prepare customer lookup

    customer_result = transform_customers(
        load_customers()
    )

    customers = customer_result["accepted"]

    # Prepare driver lookup

    driver_result = transform_drivers(
        load_drivers()
    )

    drivers = driver_result["accepted"]

    # Load payment references

    payments = load_payment_references()

    # Load rides

    df = load_rides()

    original_df = df.copy(deep=True)

    # Execute transformation

    result = transform_rides(
        df,
        customers,
        drivers,
        payments
    )

    accepted = result["accepted"]

    quarantined = result["quarantined"]

    summary = result["summary"]

    print("\n" + "=" * 80)
    print("RIDE TRANSFORMATION SUMMARY")
    print("=" * 80)

    for key, value in summary.items():

        print(f"{key:<50} | {value}")

    print("\n" + "=" * 80)
    print("FIRST FIVE ACCEPTED RIDES")
    print("=" * 80)

    print(accepted.head().to_string(index=False))

    print("\n" + "=" * 80)
    print("SAMPLE QUARANTINED RIDES")
    print("=" * 80)

    print(
        quarantined[
            [
                "ride_id",
                "customer_id",
                "distance_km",
                "rejection_reason",
                "warning_reason",
            ]
        ].head(10).to_string(index=False)
    )

    print("\n" + "=" * 80)
    print("REJECTION REASON DISTRIBUTION")
    print("=" * 80)

    print(
        quarantined["rejection_reason"]
        .value_counts()
        .to_string()
    )

    print("\n" + "=" * 80)
    print("WARNING REASON DISTRIBUTION")
    print("=" * 80)

    print(
        accepted.loc[
            accepted["has_warning"],
            "warning_reason"
        ]
        .value_counts()
        .to_string()
    )

    print("\n" + "=" * 80)
    print("TRANSFORMED DATA TYPES")
    print("=" * 80)

    print(accepted.dtypes)

    # 43. Final verification

    completed = accepted["is_completed"]

    checks = {

        "Expected raw record count":
            summary["raw_records"] == 500_000,

        "Expected duplicates removed":
            summary["duplicates_removed"] == 5_000,

        "Expected deduplicated records":
            summary["records_after_deduplication"] == 495_000,

        "Expected completed rides before quarantine":
            summary["completed_rides"] == 450_387,

        "Expected cancelled rides before quarantine":
            summary["cancelled_rides"] == 44_613,

        "Expected missing customer references":
            summary["missing_customer_references"] == 2_518,

        "Expected missing driver references":
            summary["missing_driver_references"] == 0,

        "Expected rides before customer signup":
            summary["rides_before_customer_signup"] == 63_421,

        "Expected rides before driver joining":
            summary["rides_before_driver_joining"] == 63_434,

        "Expected completed rides without payments":
            summary["completed_without_payment"] == 16_387,

        "Expected cancelled rides with payments":
            summary["cancelled_with_payment"] == 2_000,

        "Unique accepted ride IDs":
            accepted["ride_id"].is_unique,

        "Valid accepted ride IDs":
            validate_identifier(
                accepted["ride_id"],
                r"R[0-9]{7}"
            ).all(),

        "All customer references resolved":
            accepted["customer_id"].isin(
                customers["customer_id"]
            ).all(),

        "All driver references resolved":
            accepted["driver_id"].isin(
                drivers["driver_id"]
            ).all(),

        "Valid accepted ride statuses":
            accepted["status"].isin(
                ["Completed", "Cancelled"]
            ).all(),

        "No negative accepted distances":
            not accepted["distance_km"].lt(0).any(),

        "No invalid accepted durations":
            not accepted["duration_min"].le(0).any(),

        "Valid ratings":
            accepted["rating"].dropna().between(1, 5).all(),

        "Completed rides have fare":
            accepted.loc[completed, "fare"].notna().all(),

        "Completed rides have positive fare":
            accepted.loc[completed, "fare"].gt(0).all(),

        "Completed rides have duration":
            accepted.loc[completed, "duration_min"].notna().all(),

        "Ride timestamp converted":
            pd.api.types.is_datetime64_any_dtype(
                accepted["requested_at"]
            ),

        "Ride date correctly derived":
            accepted["ride_date"].eq(
                accepted["requested_at"].dt.normalize()
            ).all(),

        "Ride year correctly derived":
            accepted["ride_year"].eq(
                accepted["requested_at"].dt.year
            ).all(),

        "Ride month correctly derived":
            accepted["ride_month"].eq(
                accepted["requested_at"].dt.month
            ).all(),

        "Ride hour correctly derived":
            accepted["ride_hour"].eq(
                accepted["requested_at"].dt.hour
            ).all(),

        "Ride status indicators valid":
            (
                accepted["is_completed"]
                ^ accepted["is_cancelled"]
            ).all(),

        "No rejection reasons in accepted rides":
            accepted["rejection_reason"].eq("").all(),

        "All quarantined rides have reasons":
            quarantined["rejection_reason"].ne("").all(),

        "Warning flags match warning reasons":
            accepted["has_warning"].eq(
                accepted["warning_reason"].ne("")
            ).all(),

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

    print("\n" + "=" * 80)
    print("RIDE TRANSFORMATION VERIFICATION")
    print("=" * 80)

    for name, passed in checks.items():

        status = "PASS" if passed else "FAIL"

        print(f"{name:<60} | {status}")

    passed_count = sum(checks.values())

    print("-" * 80)

    print(f"Passed checks: {passed_count}/{len(checks)}")

    print(f"Failed checks: {len(checks) - passed_count}")

    print(
        "Status:",
        "PASSED" if all(checks.values()) else "FAILED"
    )

    print("Raw source files modified: No")

    print("=" * 80)

    if not all(checks.values()):

        raise ValueError(
            "Ride transformation verification failed"
        )


if __name__ == "__main__":
    main()