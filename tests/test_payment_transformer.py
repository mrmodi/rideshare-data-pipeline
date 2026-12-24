"""Unit tests for payment transformations."""

from decimal import Decimal

import pandas as pd
import pytest

from src.transformation.payment_transformer import (
    transform_payments
)


# ============================================================
# TEST FIXTURES
# ============================================================

@pytest.fixture
def payment_df():

    return pd.DataFrame({
        "payment_id": ["P0000001", "P0000002"],
        "ride_id": ["R0000001", "R0000002"],
        "amount": ["250.50", "150.75"],
        "method": ["UPI", "Card"],
        "status": ["Success", "Failed"],
        "paid_at": [
            "2025-01-15T10:30:00",
            "2025-01-16T11:30:00"
        ]
    })


@pytest.fixture
def accepted_rides():

    return pd.DataFrame({
        "ride_id": [
            "R0000001",
            "R0000002",
            "R0000003"
        ],
        "status": [
            "Completed",
            "Completed",
            "Cancelled"
        ],
        "fare": [
            Decimal("250.50"),
            Decimal("150.75"),
            pd.NA
        ],
        "requested_at": pd.to_datetime([
            "2025-01-15T10:00:00",
            "2025-01-16T11:00:00",
            "2025-01-14T09:00:00"
        ])
    })


@pytest.fixture
def quarantined_rides():

    return pd.DataFrame({
        "ride_id": ["R0000004"]
    })


@pytest.fixture
def payment_inputs(
    payment_df,
    accepted_rides,
    quarantined_rides
):

    return {
        "df": payment_df,
        "accepted_rides": accepted_rides,
        "quarantined_rides": quarantined_rides
    }


# ============================================================
# BASIC TRANSFORMATION
# ============================================================

def test_valid_payment_transformation(payment_inputs):

    result = transform_payments(**payment_inputs)

    assert len(result["accepted"]) == 2
    assert len(result["quarantined"]) == 0

    assert result["summary"]["raw_records"] == 2
    assert result["summary"]["accepted_records"] == 2
    assert result["summary"]["duplicates_removed"] == 0

    assert not result["accepted"]["has_warning"].any()


def test_payment_identifier_whitespace(payment_inputs):

    df = payment_inputs["df"]

    df.loc[0, "payment_id"] = "  P0000001  "
    df.loc[0, "ride_id"] = "  R0000001  "

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert accepted.loc[0, "payment_id"] == "P0000001"
    assert accepted.loc[0, "ride_id"] == "R0000001"


# ============================================================
# PAYMENT METHOD STANDARDIZATION
# ============================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("upi", "UPI"),
        ("UPI", "UPI"),
        ("  UpI  ", "UPI"),
        ("cash", "Cash"),
        ("CASH", "Cash"),
        ("card", "Card"),
        ("CARD", "Card"),
        ("wallet", "Wallet"),
        ("  WALLET  ", "Wallet")
    ]
)
def test_payment_method_standardization(
    payment_inputs,
    value,
    expected
):

    payment_inputs["df"].loc[0, "method"] = value

    result = transform_payments(**payment_inputs)

    assert result["accepted"].loc[0, "method"] == expected


# ============================================================
# PAYMENT STATUS STANDARDIZATION
# ============================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("success", "Success"),
        ("SUCCESS", "Success"),
        ("  Success  ", "Success"),
        ("failed", "Failed"),
        ("FAILED", "Failed"),
        ("  Failed  ", "Failed")
    ]
)
def test_payment_status_standardization(
    payment_inputs,
    value,
    expected
):

    payment_inputs["df"].loc[0, "status"] = value

    result = transform_payments(**payment_inputs)

    assert result["accepted"].loc[0, "status"] == expected


# ============================================================
# DUPLICATE HANDLING
# ============================================================

def test_exact_payment_duplicate(payment_inputs):

    df = payment_inputs["df"]

    payment_inputs["df"] = pd.concat(
        [df, df.iloc[[0]]],
        ignore_index=True
    )

    result = transform_payments(**payment_inputs)

    assert result["summary"]["raw_records"] == 3
    assert result["summary"]["duplicates_removed"] == 1

    assert len(result["accepted"]) == 2
    assert len(result["quarantined"]) == 0


def test_conflicting_payment_ids(payment_inputs):

    df = payment_inputs["df"]

    df.loc[1, "payment_id"] = "P0000001"

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 2
    assert len(result["accepted"]) == 0

    assert quarantined["rejection_reason"].str.contains(
        "Repeated payment ID after deduplication",
        regex=False
    ).all()


# ============================================================
# PAYMENT ID VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "P123",
        "R0000001",
        "p0000001",
        "12345678",
        "P00000001"
    ]
)
def test_invalid_payment_id(payment_inputs, value):

    payment_inputs["df"].loc[0, "payment_id"] = value

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Missing or invalid payment ID"
        in quarantined.loc[0, "rejection_reason"]
    )


# ============================================================
# RIDE ID VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "R123",
        "P0000001",
        "r0000001",
        "12345678"
    ]
)
def test_invalid_payment_ride_id(payment_inputs, value):

    payment_inputs["df"].loc[0, "ride_id"] = value

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Missing or invalid ride ID"
        in quarantined.loc[0, "rejection_reason"]
    )


# ============================================================
# RIDE RELATIONSHIP VALIDATION
# ============================================================

def test_missing_ride_reference(payment_inputs):

    payment_inputs["df"].loc[0, "ride_id"] = "R9999999"

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Ride reference not found"
        in quarantined.loc[0, "rejection_reason"]
    )


def test_quarantined_ride_reference(payment_inputs):

    payment_inputs["df"].loc[0, "ride_id"] = "R0000004"

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Associated ride quarantined"
        in quarantined.loc[0, "rejection_reason"]
    )


# ============================================================
# PAYMENT AMOUNT VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "   ",
        "abc",
        "NaN",
        "Infinity",
        "-Infinity"
    ]
)
def test_invalid_payment_amount(payment_inputs, value):

    payment_inputs["df"].loc[0, "amount"] = value

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Missing or invalid payment amount"
        in quarantined.loc[0, "rejection_reason"]
    )


@pytest.mark.parametrize(
    "value",
    ["-1", "-100", "-250.50", "-0.01"]
)
def test_negative_payment_amount(payment_inputs, value):

    payment_inputs["df"].loc[0, "amount"] = value

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Negative payment amount"
        in quarantined.loc[0, "rejection_reason"]
    )


@pytest.mark.parametrize(
    "value",
    ["0", "0.00", "0.0"]
)
def test_zero_payment_amount(payment_inputs, value):

    payment_inputs["df"].loc[0, "amount"] = value

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Zero payment amount"
        in quarantined.loc[0, "rejection_reason"]
    )


@pytest.mark.parametrize(
    "value, expected",
    [
        ("250", Decimal("250.00")),
        ("250.5", Decimal("250.50")),
        ("250.504", Decimal("250.50")),
        ("250.505", Decimal("250.51")),
        ("0.01", Decimal("0.01"))
    ]
)
def test_payment_currency_conversion(
    payment_inputs,
    value,
    expected
):

    payment_inputs["df"].loc[0, "amount"] = value

    result = transform_payments(**payment_inputs)

    amount = result["accepted"].loc[0, "amount"]

    assert isinstance(amount, Decimal)
    assert amount == expected
    assert amount.as_tuple().exponent == -2


# ============================================================
# INVALID PAYMENT METHODS AND STATUSES
# ============================================================

@pytest.mark.parametrize(
    "value",
    [None, "", "Crypto", "Cheque", "Invalid"]
)
def test_invalid_payment_method(payment_inputs, value):

    payment_inputs["df"].loc[0, "method"] = value

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Missing or unsupported payment method"
        in quarantined.loc[0, "rejection_reason"]
    )


@pytest.mark.parametrize(
    "value",
    [None, "", "Pending", "Refunded", "Invalid"]
)
def test_invalid_payment_status(payment_inputs, value):

    payment_inputs["df"].loc[0, "status"] = value

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Missing or unsupported payment status"
        in quarantined.loc[0, "rejection_reason"]
    )


# ============================================================
# PAYMENT TIMESTAMP VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "invalid",
        "2025-02-30T10:30:00",
        "2025-13-01T10:30:00"
    ]
)
def test_invalid_payment_timestamp(payment_inputs, value):

    payment_inputs["df"].loc[0, "paid_at"] = value

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Missing or invalid payment timestamp"
        in quarantined.loc[0, "rejection_reason"]
    )


def test_payment_before_ride_request(payment_inputs):

    payment_inputs["df"].loc[0, "paid_at"] = (
        "2025-01-15T09:59:59"
    )

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Payment before ride request"
        in quarantined.loc[0, "rejection_reason"]
    )


def test_payment_at_ride_request_time(payment_inputs):

    payment_inputs["df"].loc[0, "paid_at"] = (
        "2025-01-15T10:00:00"
    )

    result = transform_payments(**payment_inputs)

    assert len(result["accepted"]) == 2
    assert len(result["quarantined"]) == 0


# ============================================================
# PAYMENT WARNINGS
# ============================================================

def test_cancelled_ride_payment(payment_inputs):

    payment_inputs["df"].loc[0, "ride_id"] = "R0000003"

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert len(accepted) == 2
    assert accepted.loc[0, "has_warning"]

    assert (
        "Payment attempt for cancelled ride"
        in accepted.loc[0, "warning_reason"]
    )


def test_payment_fare_mismatch(payment_inputs):

    payment_inputs["df"].loc[0, "amount"] = "300.00"

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert len(accepted) == 2
    assert accepted.loc[0, "has_warning"]

    assert (
        "Payment amount differs from ride fare"
        in accepted.loc[0, "warning_reason"]
    )


def test_matching_payment_fare(payment_inputs):

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert not accepted["has_warning"].any()


def test_multiple_successful_payments(payment_inputs):

    df = payment_inputs["df"]

    df.loc[1, "ride_id"] = "R0000001"
    df.loc[1, "status"] = "Success"
    df.loc[1, "amount"] = "250.50"

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert len(accepted) == 2

    assert accepted["has_warning"].all()

    assert accepted["warning_reason"].str.contains(
        "Multiple successful payments for ride",
        regex=False
    ).all()


def test_failed_then_successful_payment(payment_inputs):

    df = payment_inputs["df"]

    df.loc[0, "status"] = "Failed"

    df.loc[1, "ride_id"] = "R0000001"
    df.loc[1, "status"] = "Success"
    df.loc[1, "amount"] = "250.50"

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert len(accepted) == 2
    assert not accepted["has_warning"].any()


# ============================================================
# DERIVED COLUMNS
# ============================================================

def test_payment_date_features(payment_inputs):

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert accepted.loc[0, "payment_year"] == 2025
    assert accepted.loc[0, "payment_month"] == 1

    assert accepted.loc[0, "payment_date"] == pd.Timestamp(
        "2025-01-15"
    )


def test_payment_status_indicators(payment_inputs):

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert accepted.loc[0, "is_successful"]
    assert not accepted.loc[0, "is_failed"]

    assert not accepted.loc[1, "is_successful"]
    assert accepted.loc[1, "is_failed"]


def test_successful_payment_amount(payment_inputs):

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert (
        accepted.loc[0, "successful_payment_amount"]
        == Decimal("250.50")
    )

    assert (
        accepted.loc[1, "successful_payment_amount"]
        == Decimal("0.00")
    )


def test_failed_payment_amount(payment_inputs):

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert (
        accepted.loc[0, "failed_payment_amount"]
        == Decimal("0.00")
    )

    assert (
        accepted.loc[1, "failed_payment_amount"]
        == Decimal("150.75")
    )


# ============================================================
# FINANCIAL RECONCILIATION
# ============================================================

def test_payment_financial_totals(payment_inputs):

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    successful_total = accepted[
        "successful_payment_amount"
    ].sum()

    failed_total = accepted[
        "failed_payment_amount"
    ].sum()

    total_amount = accepted["amount"].sum()

    assert successful_total == Decimal("250.50")
    assert failed_total == Decimal("150.75")
    assert total_amount == Decimal("401.25")

    assert successful_total + failed_total == total_amount


def test_payment_status_counts(payment_inputs):

    result = transform_payments(**payment_inputs)

    summary = result["summary"]

    assert summary["accepted_successful_payments"] == 1
    assert summary["accepted_failed_payments"] == 1


def test_quarantined_payment_excluded_from_totals(
    payment_inputs
):

    payment_inputs["df"].loc[0, "amount"] = "-250.50"

    result = transform_payments(**payment_inputs)

    accepted = result["accepted"]

    assert len(accepted) == 1

    assert accepted["amount"].sum() == Decimal("150.75")

    assert (
        accepted["successful_payment_amount"].sum()
        == Decimal("0.00")
    )


# ============================================================
# MULTIPLE ISSUES
# ============================================================

def test_multiple_payment_rejections(payment_inputs):

    df = payment_inputs["df"]

    df.loc[0, "amount"] = "-100"
    df.loc[0, "method"] = "Crypto"
    df.loc[0, "status"] = "Invalid"

    result = transform_payments(**payment_inputs)

    reason = result["quarantined"].loc[
        0, "rejection_reason"
    ]

    assert "Negative payment amount" in reason
    assert "Missing or unsupported payment method" in reason
    assert "Missing or unsupported payment status" in reason


def test_payment_rejection_and_warning(payment_inputs):

    df = payment_inputs["df"]

    df.loc[0, "ride_id"] = "R0000003"
    df.loc[0, "amount"] = "-100"

    result = transform_payments(**payment_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        "Negative payment amount"
        in quarantined.loc[0, "rejection_reason"]
    )

    assert (
        "Payment attempt for cancelled ride"
        in quarantined.loc[0, "warning_reason"]
    )


# ============================================================
# INPUT VALIDATION
# ============================================================

@pytest.mark.parametrize(
    "column",
    [
        "payment_id",
        "ride_id",
        "amount",
        "method",
        "status",
        "paid_at"
    ]
)
def test_missing_payment_column(payment_inputs, column):

    payment_inputs["df"] = payment_inputs["df"].drop(
        columns=[column]
    )

    with pytest.raises(ValueError, match="Missing payment columns"):

        transform_payments(**payment_inputs)


def test_empty_payment_dataset(payment_inputs):

    payment_inputs["df"] = payment_inputs["df"].iloc[0:0]

    with pytest.raises(ValueError, match="contains no records"):

        transform_payments(**payment_inputs)


def test_empty_accepted_ride_lookup(payment_inputs):

    payment_inputs["accepted_rides"] = (
        payment_inputs["accepted_rides"].iloc[0:0]
    )

    with pytest.raises(ValueError, match="lookup is empty"):

        transform_payments(**payment_inputs)


def test_duplicate_accepted_ride_lookup(payment_inputs):

    rides = payment_inputs["accepted_rides"]

    payment_inputs["accepted_rides"] = pd.concat(
        [rides, rides.iloc[[0]]],
        ignore_index=True
    )

    with pytest.raises(ValueError, match="must be unique"):

        transform_payments(**payment_inputs)


def test_overlapping_ride_lookups(payment_inputs):

    payment_inputs["quarantined_rides"] = pd.DataFrame({
        "ride_id": ["R0000001"]
    })

    with pytest.raises(ValueError, match="overlap"):

        transform_payments(**payment_inputs)


# ============================================================
# RECORD ACCOUNTING AND DATA INTEGRITY
# ============================================================

def test_payment_record_accounting(payment_inputs):

    df = payment_inputs["df"]

    df.loc[1, "amount"] = "-100"

    payment_inputs["df"] = pd.concat(
        [df, df.iloc[[0]]],
        ignore_index=True
    )

    result = transform_payments(**payment_inputs)

    summary = result["summary"]

    assert summary["raw_records"] == 3
    assert summary["duplicates_removed"] == 1
    assert summary["accepted_records"] == 1
    assert summary["quarantined_records"] == 1

    assert summary["raw_records"] == (
        summary["duplicates_removed"]
        + summary["accepted_records"]
        + summary["quarantined_records"]
    )


def test_payment_inputs_unchanged(payment_inputs):

    original = {
        key: value.copy(deep=True)
        for key, value in payment_inputs.items()
    }

    transform_payments(**payment_inputs)

    for key in original:

        pd.testing.assert_frame_equal(
            payment_inputs[key],
            original[key]
        )


def test_payment_repeatable_results(payment_inputs):

    first = transform_payments(**payment_inputs)

    second = transform_payments(**payment_inputs)

    pd.testing.assert_frame_equal(
        first["accepted"],
        second["accepted"]
    )

    pd.testing.assert_frame_equal(
        first["quarantined"],
        second["quarantined"]
    )