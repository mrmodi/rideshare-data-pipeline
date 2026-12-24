"""Consolidated verification of all ride-sharing transformations."""

from decimal import Decimal
from time import perf_counter

from src.transformation.customer_transformer import (
    load_customers,
    transform_customers
)

from src.transformation.driver_transformer import (
    load_drivers,
    transform_drivers
)

from src.transformation.ride_transformer import (
    load_rides,
    transform_rides
)

from src.transformation.payment_transformer import (
    load_payments,
    transform_payments
)

from src.utils.logger import get_logger


logger = get_logger(__name__)


# ============================================================
# EXPECTED RESULTS FOR THE CURRENT RAW DATASET
# ============================================================

EXPECTED_RESULTS = {
    "customers": {
        "raw_records": 50000,
        "duplicates_removed": 1000,
        "accepted_records": 49000,
        "quarantined_records": 0,
        "accepted_with_warnings": 345,
        "id_column": "customer_id"
    },
    "drivers": {
        "raw_records": 10000,
        "duplicates_removed": 0,
        "accepted_records": 10000,
        "quarantined_records": 0,
        "accepted_with_warnings": 162,
        "id_column": "driver_id"
    },
    "rides": {
        "raw_records": 500000,
        "duplicates_removed": 5000,
        "accepted_records": 491084,
        "quarantined_records": 3916,
        "accepted_with_warnings": 122025,
        "id_column": "ride_id"
    },
    "payments": {
        "raw_records": 440000,
        "duplicates_removed": 4000,
        "accepted_records": 429086,
        "quarantined_records": 6914,
        "accepted_with_warnings": 1976,
        "id_column": "payment_id"
    }
}


# ============================================================
# DISPLAY FUNCTIONS
# ============================================================

def print_heading(title):

    print("\n" + "=" * 85)
    print(title)
    print("=" * 85)


def print_checks(checks):

    for name, passed in checks.items():

        status = "PASS" if passed else "FAIL"

        print(f"{name:<70} | {status}")


# ============================================================
# EXECUTE ALL TRANSFORMATIONS
# ============================================================

def execute_transformations():

    logger.info("Consolidated transformation started")

    raw_customers = load_customers()
    raw_drivers = load_drivers()
    raw_rides = load_rides()
    raw_payments = load_payments()

    raw_counts = {
        "customers": len(raw_customers),
        "drivers": len(raw_drivers),
        "rides": len(raw_rides),
        "payments": len(raw_payments)
    }

    customers = transform_customers(raw_customers)

    drivers = transform_drivers(raw_drivers)

    rides = transform_rides(
        raw_rides,
        customers["accepted"],
        drivers["accepted"],
        raw_payments[["ride_id"]]
    )

    payments = transform_payments(
        raw_payments,
        rides["accepted"],
        rides["quarantined"]
    )

    results = {
        "customers": customers,
        "drivers": drivers,
        "rides": rides,
        "payments": payments
    }

    logger.info("All four transformations completed")

    return results, raw_counts


# ============================================================
# INDIVIDUAL DATASET VERIFICATION
# ============================================================

def verify_dataset(name, result, raw_count):

    expected = EXPECTED_RESULTS[name]

    accepted = result["accepted"]
    quarantined = result["quarantined"]
    summary = result["summary"]

    id_column = expected["id_column"]

    checks = {
        f"{name}_raw_count": (
            raw_count == expected["raw_records"]
            and summary["raw_records"] == raw_count
        ),

        f"{name}_duplicates_removed": (
            summary["duplicates_removed"]
            == expected["duplicates_removed"]
        ),

        f"{name}_accepted_count": (
            len(accepted)
            == summary["accepted_records"]
            == expected["accepted_records"]
        ),

        f"{name}_quarantined_count": (
            len(quarantined)
            == summary["quarantined_records"]
            == expected["quarantined_records"]
        ),

        f"{name}_warning_count": (
            int(accepted["has_warning"].sum())
            == summary["accepted_with_warnings"]
            == expected["accepted_with_warnings"]
        ),

        f"{name}_unique_accepted_ids": (
            accepted[id_column].is_unique
        ),

        f"{name}_no_missing_accepted_ids": (
            accepted[id_column].notna().all()
            and accepted[id_column].str.strip().ne("").all()
        ),

        f"{name}_accepted_rejection_reasons_empty": (
            accepted["rejection_reason"].notna().all()
            and accepted["rejection_reason"].eq("").all()
        ),

        f"{name}_quarantine_reasons_present": (
            quarantined["rejection_reason"].notna().all()
            and quarantined["rejection_reason"]
            .str.strip().ne("").all()
        ),

        f"{name}_warning_flags_valid": (
            accepted["has_warning"].notna().all()
            and accepted["warning_reason"].notna().all()
            and (
                accepted["has_warning"]
                == accepted["warning_reason"].ne("")
            ).all()
        ),

        f"{name}_deduplication_accounting": (
            summary["records_after_deduplication"]
            == raw_count - summary["duplicates_removed"]
        ),

        f"{name}_record_accounting": (
            raw_count
            == summary["duplicates_removed"]
            + len(accepted)
            + len(quarantined)
        )
    }

    return checks


# ============================================================
# RELATIONSHIP VERIFICATION
# ============================================================

def verify_relationships(results):

    customers = results["customers"]["accepted"]
    drivers = results["drivers"]["accepted"]
    rides = results["rides"]["accepted"]
    payments = results["payments"]["accepted"]

    rejected_rides = results["rides"]["quarantined"]

    ride_times = rides.set_index(
        "ride_id"
    )["requested_at"]

    payment_ride_times = payments["ride_id"].map(
        ride_times
    )

    checks = {
        "all_rides_reference_accepted_customers": (
            rides["customer_id"].isin(
                customers["customer_id"]
            ).all()
        ),

        "all_rides_reference_accepted_drivers": (
            rides["driver_id"].isin(
                drivers["driver_id"]
            ).all()
        ),

        "all_payments_reference_accepted_rides": (
            payments["ride_id"].isin(
                rides["ride_id"]
            ).all()
        ),

        "no_accepted_payments_for_quarantined_rides": (
            not payments["ride_id"].isin(
                rejected_rides["ride_id"]
            ).any()
        ),

        "payment_timestamps_valid": (
            payment_ride_times.notna().all()
            and payments["paid_at"].notna().all()
            and (
                payments["paid_at"] >= payment_ride_times
            ).all()
        )
    }

    return checks


# ============================================================
# BUSINESS RULE VERIFICATION
# ============================================================

def verify_business_rules(results):

    customers = results["customers"]["accepted"]
    drivers = results["drivers"]["accepted"]
    rides = results["rides"]["accepted"]
    payments = results["payments"]["accepted"]

    completed = rides[
        rides["status"].eq("Completed")
    ]

    checks = {
        "customer_cities_complete": (
            customers["city"].notna().all()
        ),

        "customer_unknown_city_count": (
            customers["city"].eq("Unknown").sum() == 345
        ),

        "driver_cities_complete": (
            drivers["city"].notna().all()
        ),

        "driver_unknown_city_count": (
            drivers["city"].eq("Unknown").sum() == 83
        ),

        "driver_unknown_vehicle_count": (
            drivers["vehicle_type"].eq("Unknown").sum() == 79
        ),

        "valid_vehicle_categories": (
            drivers["vehicle_type"].isin([
                "SUV",
                "Sedan",
                "Bike",
                "Auto",
                "Hatchback",
                "Unknown"
            ]).all()
        ),

        "valid_ride_statuses": (
            rides["status"].isin([
                "Completed",
                "Cancelled"
            ]).all()
        ),

        "completed_ride_fares_positive": (
            completed["fare"].notna().all()
            and completed["fare"].gt(0).all()
        ),

        "completed_ride_durations_positive": (
            completed["duration_min"].notna().all()
            and completed["duration_min"].gt(0).all()
        ),

        "no_negative_ride_distances": (
            rides["distance_km"].dropna().ge(0).all()
        ),

        "valid_ride_ratings": (
            rides["rating"].dropna().between(1, 5).all()
        ),

        "valid_payment_methods": (
            payments["method"].isin([
                "UPI",
                "Card",
                "Cash",
                "Wallet"
            ]).all()
        ),

        "valid_payment_statuses": (
            payments["status"].isin([
                "Success",
                "Failed"
            ]).all()
        ),

        "positive_payment_amounts": (
            payments["amount"].notna().all()
            and payments["amount"].gt(0).all()
        )
    }

    return checks


# ============================================================
# DERIVED COLUMN VERIFICATION
# ============================================================

def verify_derived_columns(results):

    customers = results["customers"]["accepted"]
    drivers = results["drivers"]["accepted"]
    rides = results["rides"]["accepted"]
    payments = results["payments"]["accepted"]

    date_columns = [
        (customers, "signup_date", "signup"),
        (drivers, "join_date", "join"),
        (rides, "requested_at", "ride"),
        (payments, "paid_at", "payment")
    ]

    checks = {}

    for df, date_column, prefix in date_columns:

        dates = df[date_column]

        checks[f"{prefix}_year_valid"] = (
            dates.notna().all()
            and df[f"{prefix}_year"].notna().all()
            and df[f"{prefix}_year"].eq(dates.dt.year).all()
        )

        checks[f"{prefix}_month_valid"] = (
            dates.notna().all()
            and df[f"{prefix}_month"].notna().all()
            and df[f"{prefix}_month"].eq(dates.dt.month).all()
        )

    checks["ride_hour_valid"] = (
        rides["ride_hour"].notna().all()
        and rides["ride_hour"].eq(
            rides["requested_at"].dt.hour
        ).all()
    )

    checks["ride_date_valid"] = (
        rides["ride_date"].eq(
            rides["requested_at"].dt.normalize()
        ).all()
    )

    checks["payment_date_valid"] = (
        payments["payment_date"].eq(
            payments["paid_at"].dt.normalize()
        ).all()
    )

    checks["ride_completed_indicator_valid"] = (
        rides["is_completed"].notna().all()
        and rides["is_completed"].eq(
            rides["status"].eq("Completed")
        ).all()
    )

    checks["ride_cancelled_indicator_valid"] = (
        rides["is_cancelled"].notna().all()
        and rides["is_cancelled"].eq(
            rides["status"].eq("Cancelled")
        ).all()
    )

    checks["payment_success_indicator_valid"] = (
        payments["is_successful"].notna().all()
        and payments["is_successful"].eq(
            payments["status"].eq("Success")
        ).all()
    )

    checks["payment_failed_indicator_valid"] = (
        payments["is_failed"].notna().all()
        and payments["is_failed"].eq(
            payments["status"].eq("Failed")
        ).all()
    )

    return checks


# ============================================================
# FINANCIAL VERIFICATION
# ============================================================

def verify_financial_totals(results):

    payments = results["payments"]["accepted"]

    success_mask = payments["status"].eq("Success")
    failed_mask = payments["status"].eq("Failed")

    successful_count = int(success_mask.sum())
    failed_count = int(failed_mask.sum())

    successful_total = payments.loc[
        success_mask, "amount"
    ].sum()

    failed_total = payments.loc[
        failed_mask, "amount"
    ].sum()

    total_amount = payments["amount"].sum()

    print(f"Successful payments: {successful_count:,}")
    print(f"Failed payments: {failed_count:,}")

    print(f"Successful amount: INR {successful_total:,.2f}")
    print(f"Failed amount: INR {failed_total:,.2f}")
    print(f"Total attempted amount: INR {total_amount:,.2f}")

    checks = {
        "successful_payment_count": (
            successful_count == 416207
        ),

        "failed_payment_count": (
            failed_count == 12879
        ),

        "payment_status_accounting": (
            successful_count + failed_count == len(payments)
        ),

        "successful_payment_total": (
            successful_total == Decimal("114943459.81")
        ),

        "failed_payment_total": (
            failed_total == Decimal("3555727.75")
        ),

        "total_attempted_amount": (
            total_amount == Decimal("118499187.56")
        ),

        "successful_amount_column_valid": (
            payments["successful_payment_amount"].eq(
                payments["amount"].where(
                    success_mask,
                    Decimal("0.00")
                )
            ).all()
        ),

        "failed_amount_column_valid": (
            payments["failed_payment_amount"].eq(
                payments["amount"].where(
                    failed_mask,
                    Decimal("0.00")
                )
            ).all()
        ),

        "financial_reconciliation": (
            successful_total + failed_total == total_amount
        )
    }

    return checks


# ============================================================
# OVERALL RECORD ACCOUNTING
# ============================================================

def verify_overall_counts(results, raw_counts):

    total_raw = sum(raw_counts.values())

    total_duplicates = sum(
        result["summary"]["duplicates_removed"]
        for result in results.values()
    )

    total_accepted = sum(
        len(result["accepted"])
        for result in results.values()
    )

    total_quarantined = sum(
        len(result["quarantined"])
        for result in results.values()
    )

    total_warnings = sum(
        int(result["accepted"]["has_warning"].sum())
        for result in results.values()
    )

    checks = {
        "all_four_datasets_transformed": (
            set(results) == set(EXPECTED_RESULTS)
        ),

        "total_raw_records": total_raw == 1000000,

        "total_duplicates_removed": (
            total_duplicates == 10000
        ),

        "total_accepted_records": (
            total_accepted == 979170
        ),

        "total_quarantined_records": (
            total_quarantined == 10830
        ),

        "total_accepted_with_warnings": (
            total_warnings == 124508
        ),

        "overall_record_accounting": (
            total_raw
            == total_duplicates
            + total_accepted
            + total_quarantined
        )
    }

    return checks


# ============================================================
# FINAL SUMMARY
# ============================================================

def print_summary(results):

    print_heading("FINAL TRANSFORMATION SUMMARY")

    print(
        f"{'Dataset':<14}"
        f"{'Raw':>13}"
        f"{'Duplicates':>14}"
        f"{'Accepted':>13}"
        f"{'Quarantine':>14}"
        f"{'Warnings':>13}"
    )

    print("-" * 85)

    totals = [0, 0, 0, 0, 0]

    for name, result in results.items():

        summary = result["summary"]

        values = [
            summary["raw_records"],
            summary["duplicates_removed"],
            len(result["accepted"]),
            len(result["quarantined"]),
            int(result["accepted"]["has_warning"].sum())
        ]

        totals = [
            current + value
            for current, value in zip(totals, values)
        ]

        print(
            f"{name:<14}"
            f"{values[0]:>13,}"
            f"{values[1]:>14,}"
            f"{values[2]:>13,}"
            f"{values[3]:>14,}"
            f"{values[4]:>13,}"
        )

    print("-" * 85)

    print(
        f"{'TOTAL':<14}"
        f"{totals[0]:>13,}"
        f"{totals[1]:>14,}"
        f"{totals[2]:>13,}"
        f"{totals[3]:>14,}"
        f"{totals[4]:>13,}"
    )


# ============================================================
# MAIN EXECUTION
# ============================================================

def main():

    start_time = perf_counter()

    print_heading("CONSOLIDATED TRANSFORMATION VERIFICATION")

    results, raw_counts = execute_transformations()

    all_checks = {}

    for name, result in results.items():

        print_heading(f"{name.upper()} VERIFICATION")

        checks = verify_dataset(
            name,
            result,
            raw_counts[name]
        )

        print_checks(checks)

        all_checks.update(checks)

    print_heading("RELATIONSHIP VERIFICATION")

    checks = verify_relationships(results)

    print_checks(checks)
    all_checks.update(checks)

    print_heading("BUSINESS RULE VERIFICATION")

    checks = verify_business_rules(results)

    print_checks(checks)
    all_checks.update(checks)

    print_heading("DERIVED COLUMN VERIFICATION")

    checks = verify_derived_columns(results)

    print_checks(checks)
    all_checks.update(checks)

    print_heading("FINANCIAL RECONCILIATION")

    checks = verify_financial_totals(results)

    print_checks(checks)
    all_checks.update(checks)

    print_heading("OVERALL RECORD VERIFICATION")

    checks = verify_overall_counts(
        results,
        raw_counts
    )

    print_checks(checks)
    all_checks.update(checks)

    print_summary(results)

    passed = sum(bool(value) for value in all_checks.values())

    total = len(all_checks)

    failed = total - passed

    duration = perf_counter() - start_time

    print("-" * 85)

    print(f"Passed checks: {passed}/{total}")
    print(f"Failed checks: {failed}")
    print(f"Execution time: {duration:.4f} seconds")

    print("Database loading performed: No")

    if failed:

        print("Status: FAILED")

        print("\nFAILED CHECKS")

        for name, status in all_checks.items():

            if not status:
                print(name)

        logger.error(
            "Transformation verification failed | "
            "Passed: %s | Failed: %s",
            passed,
            failed
        )

        raise AssertionError(
            "Consolidated transformation verification failed"
        )

    print("Status: PASSED")
    print("=" * 85)

    logger.info(
        "Transformation verification completed | "
        "Passed: %s/%s | Duration: %.4f seconds",
        passed,
        total,
        duration
    )


if __name__ == "__main__":
    main()