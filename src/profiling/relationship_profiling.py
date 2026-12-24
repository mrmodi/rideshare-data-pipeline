"""Profile relationships between ride-sharing datasets."""

import time

import pandas as pd

from src.config.settings import (
    RAW_CUSTOMERS_FILE,
    DEFAULT_ENCODING,
)

from src.profiling.driver_profiling import load_drivers
from src.profiling.ride_profiling import load_rides
from src.profiling.payment_profiling import load_payments


def print_section(title):

    print("\n" + "=" * 75)
    print(title)
    print("=" * 75)


def print_metric(name, value):

    print(f"{name:<52} | {value:>12,}")


def profile_relationships():

    start_time = time.perf_counter()

    # 1. Load all four datasets

    customers = pd.read_csv(
        RAW_CUSTOMERS_FILE,
        encoding=DEFAULT_ENCODING,
        dtype="string",
        keep_default_na=False
    )

    drivers = load_drivers()
    rides = load_rides()
    payments = load_payments()

    print_section("RAW DATASET COUNTS")

    print_metric("Customers", len(customers))
    print_metric("Drivers", len(drivers))
    print_metric("Rides", len(rides))
    print_metric("Payments", len(payments))

    # 2. Remove exact duplicates temporarily

    customers = customers.drop_duplicates()
    drivers = drivers.drop_duplicates()
    rides = rides.drop_duplicates()
    payments = payments.drop_duplicates()

    print_section("DATASET COUNTS AFTER TEMPORARY DEDUPLICATION")

    print_metric("Customers", len(customers))
    print_metric("Drivers", len(drivers))
    print_metric("Rides", len(rides))
    print_metric("Payments", len(payments))

    # Prevent incorrect joins caused by duplicate primary IDs

    if not customers["customer_id"].is_unique:
        raise ValueError("Customer IDs are not unique")

    if not drivers["driver_id"].is_unique:
        raise ValueError("Driver IDs are not unique")

    if not rides["ride_id"].is_unique:
        raise ValueError("Ride IDs are not unique")

    if not payments["payment_id"].is_unique:
        raise ValueError("Payment IDs are not unique")

    # 3. Customer reference verification

    missing_customer = ~rides["customer_id"].isin(
        customers["customer_id"]
    )

    # 4. Driver reference verification

    missing_driver = ~rides["driver_id"].isin(
        drivers["driver_id"]
    )

    # 5. Ride reference verification

    missing_ride = ~payments["ride_id"].isin(
        rides["ride_id"]
    )

    print_section("REFERENTIAL INTEGRITY PROFILING")

    print_metric(
        "Rides referencing missing customers",
        int(missing_customer.sum())
    )

    print_metric(
        "Rides referencing missing drivers",
        int(missing_driver.sum())
    )

    print_metric(
        "Payments referencing missing rides",
        int(missing_ride.sum())
    )

    # 6. Standardize ride status temporarily

    ride_status = (
        rides["status"]
        .astype("string")
        .str.strip()
        .str.lower()
    )

    completed = ride_status.eq("completed")

    cancelled = ride_status.eq("cancelled")

    # 7. Identify rides having payment records

    has_payment = rides["ride_id"].isin(
        payments["ride_id"]
    )

    completed_without_payment = completed & ~has_payment

    cancelled_with_payment = cancelled & has_payment

    print_section("RIDE AND PAYMENT COVERAGE")

    print_metric(
        "Total completed rides",
        int(completed.sum())
    )

    print_metric(
        "Total cancelled rides",
        int(cancelled.sum())
    )

    print_metric(
        "Completed rides with payment attempts",
        int((completed & has_payment).sum())
    )

    print_metric(
        "Completed rides without payment attempts",
        int(completed_without_payment.sum())
    )

    print_metric(
        "Cancelled rides with payment attempts",
        int(cancelled_with_payment.sum())
    )

    print_metric(
        "Cancelled rides without payment attempts",
        int((cancelled & ~has_payment).sum())
    )

    # 8. Join payments with rides

    payment_rides = payments.merge(
        rides[
            [
                "ride_id",
                "fare",
                "requested_at",
                "status",
            ]
        ],
        on="ride_id",
        how="left",
        suffixes=("_payment", "_ride"),
        validate="many_to_one",
        indicator=True
    )

    # 9. Convert financial values for comparison

    amount = pd.to_numeric(
        payment_rides["amount"],
        errors="coerce"
    )

    fare = pd.to_numeric(
        payment_rides["fare"],
        errors="coerce"
    )

    matched_ride = payment_rides["_merge"].eq("both")

    comparable = (
        matched_ride
        & amount.notna()
        & fare.notna()
    )

    amount_matches = (
        comparable
        & amount.round(2).eq(fare.round(2))
    )

    amount_mismatch = (
        comparable
        & amount.round(2).ne(fare.round(2))
    )

    missing_amount_with_fare = (
        matched_ride
        & amount.isna()
        & fare.notna()
    )

    missing_amount_without_fare = (
        amount.isna()
        & fare.isna()
    )

    negative_amount = amount.lt(0)

    print_section("PAYMENT AND FARE RECONCILIATION")

    print_metric(
        "Comparable payment records",
        int(comparable.sum())
    )

    print_metric(
        "Matching payment amounts",
        int(amount_matches.sum())
    )

    print_metric(
        "Mismatched payment amounts",
        int(amount_mismatch.sum())
    )

    print_metric(
        "Missing payment amount with available fare",
        int(missing_amount_with_fare.sum())
    )

    print_metric(
        "Missing payment amount without available fare",
        int(missing_amount_without_fare.sum())
    )

    print_metric(
        "Negative payment amounts",
        int(negative_amount.sum())
    )

    print_metric(
        "Positive payment amounts differing from fare",
        int((amount_mismatch & amount.gt(0)).sum())
    )

    # 10. Payment timestamp verification

    paid_at = pd.to_datetime(
        payment_rides["paid_at"],
        errors="coerce"
    )

    requested_at = pd.to_datetime(
        payment_rides["requested_at"],
        errors="coerce"
    )

    payment_before_request = (
        matched_ride
        & paid_at.notna()
        & requested_at.notna()
        & (paid_at < requested_at)
    )

    # 11. Join rides with customers

    ride_customers = rides[
        ["ride_id", "customer_id", "requested_at"]
    ].merge(
        customers[["customer_id", "signup_date"]],
        on="customer_id",
        how="left",
        validate="many_to_one"
    )

    ride_date = pd.to_datetime(
        ride_customers["requested_at"],
        errors="coerce"
    ).dt.normalize()

    signup_date = pd.to_datetime(
        ride_customers["signup_date"],
        errors="coerce"
    )

    ride_before_signup = (
        signup_date.notna()
        & ride_date.notna()
        & (ride_date < signup_date)
    )

    # 12. Join rides with drivers

    ride_drivers = rides[
        ["ride_id", "driver_id", "requested_at"]
    ].merge(
        drivers[["driver_id", "join_date"]],
        on="driver_id",
        how="left",
        validate="many_to_one"
    )

    driver_ride_date = pd.to_datetime(
        ride_drivers["requested_at"],
        errors="coerce"
    ).dt.normalize()

    join_date = pd.to_datetime(
        ride_drivers["join_date"],
        errors="coerce"
    )

    ride_before_join = (
        join_date.notna()
        & driver_ride_date.notna()
        & (driver_ride_date < join_date)
    )

    print_section("DATE AND TIME RELATIONSHIP PROFILING")

    print_metric(
        "Payments before ride request",
        int(payment_before_request.sum())
    )

    print_metric(
        "Rides before customer signup",
        int(ride_before_signup.sum())
    )

    print_metric(
        "Rides before driver joining",
        int(ride_before_join.sum())
    )

    # 13. Display sample issues

    samples = {
        "Missing customer references":
            rides.loc[missing_customer],

        "Missing driver references":
            rides.loc[missing_driver],

        "Missing ride references":
            payments.loc[missing_ride],

        "Completed rides without payment":
            rides.loc[completed_without_payment],

        "Cancelled rides with payment":
            rides.loc[cancelled_with_payment],

        "Payment amount mismatches":
            payment_rides.loc[amount_mismatch],

        "Missing payment amount with fare":
            payment_rides.loc[missing_amount_with_fare],

        "Payment before ride request":
            payment_rides.loc[payment_before_request],

        "Ride before customer signup":
            ride_customers.loc[ride_before_signup],

        "Ride before driver joining":
            ride_drivers.loc[ride_before_join],
    }

    for title, sample in samples.items():

        if not sample.empty:

            print_section(title.upper())

            print(
                sample.head(5).to_string(index=False)
            )

    # 14. Final verification

    checks = {
        "Unique customer IDs":
            customers["customer_id"].is_unique,

        "Unique driver IDs":
            drivers["driver_id"].is_unique,

        "Unique ride IDs":
            rides["ride_id"].is_unique,

        "Unique payment IDs":
            payments["payment_id"].is_unique,

        "Payment join record count preserved":
            len(payment_rides) == len(payments),

        "Customer join record count preserved":
            len(ride_customers) == len(rides),

        "Driver join record count preserved":
            len(ride_drivers) == len(rides),

        "Completed ride accounting":
            int((completed & has_payment).sum())
            + int(completed_without_payment.sum())
            == int(completed.sum()),

        "Cancelled ride accounting":
            int(cancelled_with_payment.sum())
            + int((cancelled & ~has_payment).sum())
            == int(cancelled.sum()),

        "Financial comparison accounting":
            int(amount_matches.sum())
            + int(amount_mismatch.sum())
            == int(comparable.sum()),

        "Missing ride reference accounting":
            int(missing_ride.sum())
            == int(payment_rides["_merge"].eq("left_only").sum()),
    }

    print_section("RELATIONSHIP PROFILING VERIFICATION")

    for check, passed in checks.items():

        result = "PASS" if passed else "FAIL"

        print(f"{check:<52} | {result}")

    passed_checks = sum(checks.values())

    duration = time.perf_counter() - start_time

    print("-" * 75)

    print(f"Passed checks: {passed_checks}/{len(checks)}")
    print(f"Execution time: {duration:.4f} seconds")
    print("Raw files modified: No")

    print(
        "Status:",
        "PASSED" if all(checks.values()) else "FAILED"
    )

    print("=" * 75)

    if not all(checks.values()):
        raise ValueError(
            "Relationship profiling verification failed"
        )


if __name__ == "__main__":
    profile_relationships()