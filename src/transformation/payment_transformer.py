"""Transform and validate raw payment records."""

import time

from decimal import Decimal

import ijson
import pandas as pd

from src.config.settings import RAW_PAYMENTS_FILE

from src.utils.logger import get_logger

from src.transformation.customer_transformer import (
    load_customers,
    transform_customers,
)

from src.transformation.driver_transformer import (
    load_drivers,
    transform_drivers,
)

from src.transformation.ride_transformer import (
    load_rides,
    transform_rides,
)

from src.transformation.common_transformations import (
    remove_exact_duplicates,
    clean_text,
    standardize_category,
    convert_datetime,
    convert_currency,
    add_date_features,
    validate_identifier,
    add_issue,
    split_records,
)


logger = get_logger(__name__)


# Payment method mapping

PAYMENT_METHOD_MAPPING = {
    "upi": "UPI",
    "cash": "Cash",
    "card": "Card",
    "wallet": "Wallet",
}


# Payment status mapping

PAYMENT_STATUS_MAPPING = {
    "success": "Success",
    "failed": "Failed",
}


ZERO_AMOUNT = Decimal("0.00")


# 1. Load payment records

def load_payments():
    """Read payment records from raw JSON."""

    with open(RAW_PAYMENTS_FILE, "rb") as file:

        records = ijson.items(file, "item")

        df = pd.DataFrame.from_records(records)

    return df


# 2. Transform payment records

def transform_payments(df, accepted_rides, quarantined_rides):

    """Clean payments and validate ride relationships."""

    start_time = time.perf_counter()

    logger.info("Payment transformation started")

    try:

        # 3. Verify required columns

        required_columns = {
            "payment_id",
            "ride_id",
            "amount",
            "method",
            "status",
            "paid_at",
        }

        missing_columns = required_columns - set(df.columns)

        if missing_columns:

            raise ValueError(
                f"Missing payment columns: {sorted(missing_columns)}"
            )

        if df.empty:

            raise ValueError(
                "Payment dataset contains no records"
            )

        # 4. Verify ride lookup datasets

        if accepted_rides.empty:

            raise ValueError(
                "Accepted ride lookup is empty"
            )

        if not accepted_rides["ride_id"].is_unique:

            raise ValueError(
                "Accepted ride IDs must be unique"
            )

        if accepted_rides["ride_id"].isin(
            quarantined_rides["ride_id"]
        ).any():

            raise ValueError(
                "Ride IDs overlap between accepted and quarantined rides"
            )

        # 5. Store raw record count

        raw_count = len(df)

        logger.info(
            "Raw payment records: %s",
            raw_count
        )

        # 6. Remove exact duplicates

        payments, duplicate_count = remove_exact_duplicates(df)

        deduplicated_count = len(payments)

        logger.info(
            "Payment duplicates removed: %s",
            duplicate_count
        )

        # 7. Clean identifiers

        for column in ["payment_id", "ride_id"]:

            payments[column] = clean_text(
                payments[column]
            )

        # 8. Standardize payment methods

        payments["method"] = standardize_category(
            payments["method"],
            PAYMENT_METHOD_MAPPING
        )

        # 9. Standardize payment statuses

        payments["status"] = standardize_category(
            payments["status"],
            PAYMENT_STATUS_MAPPING
        )

        # 10. Convert payment amount

        payments["amount"] = convert_currency(
            payments["amount"]
        )

        # 11. Convert payment timestamp

        payments["paid_at"] = convert_datetime(
            payments["paid_at"],
            "%Y-%m-%dT%H:%M:%S"
        )

        # 12. Create derived date columns

        payments = add_date_features(
            payments,
            date_column="paid_at",
            prefix="payment",
            include_date=True
        )

        # 13. Create payment indicators

        payments["is_successful"] = (
            payments["status"]
            .eq("Success")
            .fillna(False)
        )

        payments["is_failed"] = (
            payments["status"]
            .eq("Failed")
            .fillna(False)
        )

        successful = payments["is_successful"]

        failed = payments["is_failed"]

        # 14. Create derived financial measures

        payments["successful_payment_amount"] = (
            payments["amount"].where(
                successful,
                ZERO_AMOUNT
            )
        )

        payments["failed_payment_amount"] = (
            payments["amount"].where(
                failed,
                ZERO_AMOUNT
            )
        )

        logger.info(
            "Payment cleaning and type conversion completed"
        )

        # 15. Create empty issue Series

        rejection_reasons = pd.Series(
            "",
            index=payments.index,
            dtype="string"
        )

        warning_reasons = pd.Series(
            "",
            index=payments.index,
            dtype="string"
        )

        # 16. Validate payment IDs

        valid_payment_ids = validate_identifier(
            payments["payment_id"],
            r"P[0-9]{7}"
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            ~valid_payment_ids,
            "Missing or invalid payment ID"
        )

        # 17. Validate repeated payment IDs

        repeated_payment_ids = (
            payments["payment_id"].notna()
            & payments["payment_id"].duplicated(keep=False)
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            repeated_payment_ids,
            "Repeated payment ID after deduplication"
        )

        # 18. Validate ride ID format

        valid_ride_ids = validate_identifier(
            payments["ride_id"],
            r"R[0-9]{7}"
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            ~valid_ride_ids,
            "Missing or invalid ride ID"
        )

        # 19. Check accepted ride references

        accepted_reference = payments["ride_id"].isin(
            accepted_rides["ride_id"]
        )

        # 20. Check quarantined ride references

        quarantined_reference = payments["ride_id"].isin(
            quarantined_rides["ride_id"].dropna()
        )

        # 21. Identify missing ride references

        missing_reference = (
            valid_ride_ids
            & ~accepted_reference
            & ~quarantined_reference
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            missing_reference,
            "Ride reference not found"
        )

        # 22. Identify quarantined ride references

        rejection_reasons = add_issue(
            rejection_reasons,
            quarantined_reference,
            "Associated ride quarantined"
        )

        # 23. Validate missing payment amounts

        missing_amount = payments["amount"].isna()

        rejection_reasons = add_issue(
            rejection_reasons,
            missing_amount,
            "Missing or invalid payment amount"
        )

        # 24. Validate negative payment amounts

        negative_amount = payments["amount"].map(
            lambda value: (
                value < ZERO_AMOUNT
                if pd.notna(value)
                else False
            )
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            negative_amount,
            "Negative payment amount"
        )

        # 25. Validate zero payment amounts

        zero_amount = payments["amount"].map(
            lambda value: (
                value == ZERO_AMOUNT
                if pd.notna(value)
                else False
            )
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            zero_amount,
            "Zero payment amount"
        )

        # 26. Validate payment methods

        allowed_methods = set(
            PAYMENT_METHOD_MAPPING.values()
        )

        invalid_method = (
            ~payments["method"].isin(allowed_methods)
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            invalid_method,
            "Missing or unsupported payment method"
        )

        # 27. Validate payment statuses

        allowed_statuses = set(
            PAYMENT_STATUS_MAPPING.values()
        )

        invalid_status = (
            ~payments["status"].isin(allowed_statuses)
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            invalid_status,
            "Missing or unsupported payment status"
        )

        # 28. Validate payment timestamps

        invalid_timestamp = payments["paid_at"].isna()

        rejection_reasons = add_issue(
            rejection_reasons,
            invalid_timestamp,
            "Missing or invalid payment timestamp"
        )

        # 29. Prepare accepted ride lookup

        ride_lookup = accepted_rides.set_index("ride_id")

        ride_request_times = payments["ride_id"].map(
            ride_lookup["requested_at"]
        )

        ride_fares = payments["ride_id"].map(
            ride_lookup["fare"]
        )

        ride_statuses = payments["ride_id"].map(
            ride_lookup["status"]
        )

        # 30. Validate payment before ride request

        payment_before_ride = (
            accepted_reference
            & payments["paid_at"].notna()
            & ride_request_times.notna()
            & (payments["paid_at"] < ride_request_times)
        )

        rejection_reasons = add_issue(
            rejection_reasons,
            payment_before_ride,
            "Payment before ride request"
        )

        logger.info(
            "Payment rejection rules evaluated"
        )

        # 31. Identify payments for cancelled rides

        cancelled_ride_payment = (
            accepted_reference
            & ride_statuses.eq("Cancelled")
        )

        warning_reasons = add_issue(
            warning_reasons,
            cancelled_ride_payment,
            "Payment attempt for cancelled ride"
        )

        # 32. Compare payment amounts with ride fares

        comparable = (
            accepted_reference
            & payments["amount"].notna()
            & ride_fares.notna()
            & ~negative_amount
            & ~zero_amount
        )

        amount_mismatch = pd.Series(
            False,
            index=payments.index,
            dtype=bool
        )

        amount_mismatch.loc[comparable] = (
            payments.loc[comparable, "amount"]
            .ne(ride_fares.loc[comparable])
        )

        warning_reasons = add_issue(
            warning_reasons,
            amount_mismatch,
            "Payment amount differs from ride fare"
        )

        # 33. Identify multiple successful payments

        successful_counts = (
            payments.loc[
                successful & valid_ride_ids & valid_payment_ids
            ]
            .groupby("ride_id")["payment_id"]
            .nunique()
        )

        multiple_success_ids = successful_counts[
            successful_counts > 1
        ].index

        multiple_success = (
            successful
            & payments["ride_id"].isin(multiple_success_ids)
        )

        warning_reasons = add_issue(
            warning_reasons,
            multiple_success,
            "Multiple successful payments for ride"
        )

        logger.info(
            "Payment warning rules evaluated"
        )

        # 34. Separate accepted and quarantined payments

        accepted, quarantined = split_records(
            payments,
            rejection_reasons,
            warning_reasons
        )

        # 35. Calculate transformation statistics

        accepted_count = len(accepted)

        quarantined_count = len(quarantined)

        warning_count = int(
            accepted["has_warning"].sum()
        )

        # 36. Verify record accounting

        if (
            duplicate_count
            + accepted_count
            + quarantined_count
            != raw_count
        ):

            raise ValueError(
                "Payment record accounting failed"
            )

        if not accepted["payment_id"].is_unique:

            raise ValueError(
                "Duplicate payment IDs found in accepted records"
            )

        # 37. Calculate financial totals

        successful_total = accepted[
            "successful_payment_amount"
        ].sum()

        failed_total = accepted[
            "failed_payment_amount"
        ].sum()

        accepted_total = accepted["amount"].sum()

        duration = time.perf_counter() - start_time

        # 38. Create transformation summary

        summary = {
            "raw_records": raw_count,
            "duplicates_removed": duplicate_count,
            "records_after_deduplication": deduplicated_count,
            "accepted_records": accepted_count,
            "quarantined_records": quarantined_count,
            "accepted_with_warnings": warning_count,
            "missing_ride_references": int(
                missing_reference.sum()
            ),
            "quarantined_ride_references": int(
                quarantined_reference.sum()
            ),
            "missing_payment_amounts": int(
                missing_amount.sum()
            ),
            "negative_payment_amounts": int(
                negative_amount.sum()
            ),
            "zero_payment_amounts": int(
                zero_amount.sum()
            ),
            "payments_before_ride": int(
                payment_before_ride.sum()
            ),
            "cancelled_ride_payment_attempts": int(
                cancelled_ride_payment.sum()
            ),
            "positive_amount_mismatches": int(
                amount_mismatch.sum()
            ),
            "multiple_successful_payment_rides": len(
                multiple_success_ids
            ),
            "accepted_successful_payments": int(
                accepted["is_successful"].sum()
            ),
            "accepted_failed_payments": int(
                accepted["is_failed"].sum()
            ),
            "successful_payment_total": successful_total,
            "failed_payment_total": failed_total,
            "accepted_attempt_amount_total": accepted_total,
            "execution_time": round(duration, 4),
        }

        logger.info(
            "Payment transformation completed | "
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
            "Payment transformation failed"
        )

        raise


# 39. Execute payment transformation independently

def main():

    # Prepare customers and drivers

    customers = transform_customers(
        load_customers()
    )["accepted"]

    drivers = transform_drivers(
        load_drivers()
    )["accepted"]

    # Load payments once

    df = load_payments()

    original_df = df.copy(deep=True)

    # Prepare transformed rides

    ride_result = transform_rides(
        load_rides(),
        customers,
        drivers,
        df[["ride_id"]]
    )

    accepted_rides = ride_result["accepted"]

    quarantined_rides = ride_result["quarantined"]

    # Transform payments

    result = transform_payments(
        df,
        accepted_rides,
        quarantined_rides
    )

    accepted = result["accepted"]

    quarantined = result["quarantined"]

    summary = result["summary"]

    print("\n" + "=" * 80)
    print("PAYMENT TRANSFORMATION SUMMARY")
    print("=" * 80)

    for key, value in summary.items():

        print(f"{key:<50} | {value}")

    print("\n" + "=" * 80)
    print("FIRST FIVE ACCEPTED PAYMENTS")
    print("=" * 80)

    print(accepted.head().to_string(index=False))

    print("\n" + "=" * 80)
    print("SAMPLE QUARANTINED PAYMENTS")
    print("=" * 80)

    print(
        quarantined[
            [
                "payment_id",
                "ride_id",
                "amount",
                "status",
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
    print("PAYMENT METHOD DISTRIBUTION")
    print("=" * 80)

    print(
        accepted["method"]
        .value_counts()
        .to_string()
    )

    print("\n" + "=" * 80)
    print("PAYMENT STATUS DISTRIBUTION")
    print("=" * 80)

    print(
        accepted["status"]
        .value_counts()
        .to_string()
    )

    print("\n" + "=" * 80)
    print("TRANSFORMED DATA TYPES")
    print("=" * 80)

    print(accepted.dtypes)

    # 40. Final verification

    successful = accepted["is_successful"]

    failed = accepted["is_failed"]

    checks = {

        "Expected raw record count":
            summary["raw_records"] == 440_000,

        "Expected duplicate removal":
            summary["duplicates_removed"] == 4_000,

        "Expected deduplicated records":
            summary["records_after_deduplication"] == 436_000,

        "Expected missing amounts after deduplication":
            summary["missing_payment_amounts"] == 2_185,

        "Expected negative payment amounts":
            summary["negative_payment_amounts"] == 1_194,

        "No zero payment amounts":
            summary["zero_payment_amounts"] == 0,

        "No missing ride references":
            summary["missing_ride_references"] == 0,

        "No payments before accepted ride request":
            summary["payments_before_ride"] == 0,

        "No positive payment amount mismatches":
            summary["positive_amount_mismatches"] == 0,

        "No multiple successful payment rides":
            summary["multiple_successful_payment_rides"] == 0,

        "Unique accepted payment IDs":
            accepted["payment_id"].is_unique,

        "Valid accepted payment IDs":
            validate_identifier(
                accepted["payment_id"],
                r"P[0-9]{7}"
            ).all(),

        "Valid accepted ride IDs":
            validate_identifier(
                accepted["ride_id"],
                r"R[0-9]{7}"
            ).all(),

        "All accepted ride references resolved":
            accepted["ride_id"].isin(
                accepted_rides["ride_id"]
            ).all(),

        "No quarantined ride references accepted":
            not accepted["ride_id"].isin(
                quarantined_rides["ride_id"]
            ).any(),

        "No missing payment amounts":
            accepted["amount"].notna().all(),

        "All accepted amounts positive":
            accepted["amount"].gt(ZERO_AMOUNT).all(),

        "All accepted amounts are Decimal":
            accepted["amount"].map(
                lambda value: isinstance(value, Decimal)
            ).all(),

        "Valid payment methods":
            accepted["method"].isin(
                PAYMENT_METHOD_MAPPING.values()
            ).all(),

        "Valid payment statuses":
            accepted["status"].isin(
                PAYMENT_STATUS_MAPPING.values()
            ).all(),

        "UPI capitalization preserved":
            accepted["method"].eq("UPI").any(),

        "No missing payment timestamps":
            accepted["paid_at"].notna().all(),

        "Payment timestamp converted":
            pd.api.types.is_datetime64_any_dtype(
                accepted["paid_at"]
            ),

        "Payment date correctly derived":
            accepted["payment_date"].eq(
                accepted["paid_at"].dt.normalize()
            ).all(),

        "Payment year correctly derived":
            accepted["payment_year"].eq(
                accepted["paid_at"].dt.year
            ).all(),

        "Payment month correctly derived":
            accepted["payment_month"].eq(
                accepted["paid_at"].dt.month
            ).all(),

        "Payment indicators mutually exclusive":
            (successful ^ failed).all(),

        "Successful payment amounts correct":
            accepted.loc[
                successful, "successful_payment_amount"
            ].eq(
                accepted.loc[successful, "amount"]
            ).all(),

        "Failed payments contribute zero success amount":
            accepted.loc[
                failed, "successful_payment_amount"
            ].eq(ZERO_AMOUNT).all(),

        "Failed payment amounts correct":
            accepted.loc[
                failed, "failed_payment_amount"
            ].eq(
                accepted.loc[failed, "amount"]
            ).all(),

        "Successful payments contribute zero failed amount":
            accepted.loc[
                successful, "failed_payment_amount"
            ].eq(ZERO_AMOUNT).all(),

        "Payment status accounting":
            int(successful.sum()) + int(failed.sum())
            == len(accepted),

        "Financial amount reconciliation":
            (
                summary["successful_payment_total"]
                + summary["failed_payment_total"]
                == summary["accepted_attempt_amount_total"]
            ),

        "No rejection reasons in accepted payments":
            accepted["rejection_reason"].eq("").all(),

        "All quarantined payments have reasons":
            quarantined["rejection_reason"].ne("").all(),

        "Warning flags correctly assigned":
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
    print("PAYMENT TRANSFORMATION VERIFICATION")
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
            "Payment transformation verification failed"
        )


if __name__ == "__main__":
    main()