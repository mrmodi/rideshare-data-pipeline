"""Unit tests for ride transformation."""

from decimal import Decimal

import pandas as pd
import pytest

from src.transformation.ride_transformer import (
    transform_rides,
)


# =========================================================
# 1. CUSTOMER FIXTURE
# =========================================================

@pytest.fixture
def customer_data():

    return pd.DataFrame({
        "customer_id": [
            "C000001",
            "C000002",
            "C000003",
        ],
        "signup_date": pd.to_datetime([
            "2024-01-01",
            "2024-02-01",
            "2024-03-01",
        ]),
    })


# =========================================================
# 2. DRIVER FIXTURE
# =========================================================

@pytest.fixture
def driver_data():

    return pd.DataFrame({
        "driver_id": [
            "D00001",
            "D00002",
            "D00003",
        ],
        "join_date": pd.to_datetime([
            "2024-01-01",
            "2024-02-01",
            "2024-03-01",
        ]),
    })


# =========================================================
# 3. PAYMENT FIXTURE
# =========================================================

@pytest.fixture
def payment_data():

    return pd.DataFrame({
        "ride_id": [
            "R0000001",
            "R0000002",
        ]
    })


# =========================================================
# 4. RIDE FIXTURE
# =========================================================

@pytest.fixture
def ride_data():

    return pd.DataFrame({
        "ride_id": [
            "R0000001",
            "R0000002",
            "R0000003",
        ],
        "customer_id": [
            "C000001",
            "C000002",
            "C000003",
        ],
        "driver_id": [
            "D00001",
            "D00002",
            "D00003",
        ],
        "requested_at": [
            "2025-01-15T10:30:00",
            "2025-02-20T14:45:00",
            "2025-03-10T18:15:00",
        ],
        "status": [
            "completed",
            "Completed",
            "cancelled",
        ],
        "cancelled_by": [
            None,
            None,
            "customer",
        ],
        "fare": [
            250.50,
            150.75,
            None,
        ],
        "distance_km": [
            12.5,
            8.5,
            None,
        ],
        "duration_min": [
            30,
            20,
            None,
        ],
        "rating": [
            5,
            4,
            None,
        ],
    })


# =========================================================
# 5. COMBINED FIXTURE
# =========================================================

@pytest.fixture
def ride_inputs(
    ride_data,
    customer_data,
    driver_data,
    payment_data
):

    return {
        "df": ride_data,
        "customers": customer_data,
        "drivers": driver_data,
        "payments": payment_data,
    }


# =========================================================
# 6. SUCCESSFUL TRANSFORMATION
# =========================================================

def test_valid_ride_transformation(ride_inputs):

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    quarantined = result["quarantined"]

    summary = result["summary"]

    assert len(accepted) == 3
    assert quarantined.empty

    assert summary["raw_records"] == 3
    assert summary["duplicates_removed"] == 0
    assert summary["accepted_records"] == 3
    assert summary["quarantined_records"] == 0
    assert summary["accepted_with_warnings"] == 0

    assert summary["completed_rides"] == 2
    assert summary["cancelled_rides"] == 1


# =========================================================
# 7. TEXT AND CATEGORY STANDARDIZATION
# =========================================================

def test_ride_status_standardization(ride_inputs):

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert accepted["status"].tolist() == [
        "Completed",
        "Completed",
        "Cancelled",
    ]


def test_cancellation_actor_standardization(ride_inputs):

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert accepted.loc[2, "cancelled_by"] == "Customer"

    assert pd.isna(accepted.loc[0, "cancelled_by"])


def test_ride_identifier_whitespace(ride_inputs):

    ride_inputs["df"].loc[0, "ride_id"] = " R0000001 "

    ride_inputs["df"].loc[0, "customer_id"] = " C000001 "

    ride_inputs["df"].loc[0, "driver_id"] = " D00001 "

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert accepted.loc[0, "ride_id"] == "R0000001"

    assert accepted.loc[0, "customer_id"] == "C000001"

    assert accepted.loc[0, "driver_id"] == "D00001"

    assert result["quarantined"].empty


# =========================================================
# 8. DUPLICATE HANDLING
# =========================================================

def test_exact_ride_duplicate(ride_inputs):

    df = ride_inputs["df"]

    ride_inputs["df"] = pd.concat(
        [
            df,
            df.iloc[[0]]
        ],
        ignore_index=True
    )

    result = transform_rides(**ride_inputs)

    assert result["summary"]["raw_records"] == 4

    assert result["summary"]["duplicates_removed"] == 1

    assert len(result["accepted"]) == 3

    assert result["quarantined"].empty


def test_conflicting_ride_ids(ride_inputs):

    ride_inputs["df"].loc[1, "ride_id"] = "R0000001"

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 2

    assert quarantined["rejection_reason"].eq(
        "Repeated ride ID after deduplication"
    ).all()


# =========================================================
# 9. RIDE IDENTIFIER VALIDATION
# =========================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "R123",
        "C0000001",
        "r0000001",
        "12345678",
    ]
)
def test_invalid_ride_id(ride_inputs, value):

    ride_inputs["df"].loc[0, "ride_id"] = value

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Missing or invalid ride ID"
    )


# =========================================================
# 10. CROSS-DATASET REFERENCE VALIDATION
# =========================================================

def test_missing_customer_reference(ride_inputs):

    ride_inputs["df"].loc[0, "customer_id"] = "C999999"

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Customer reference not found"
    )

    assert result["summary"]["missing_customer_references"] == 1


def test_missing_driver_reference(ride_inputs):

    ride_inputs["df"].loc[0, "driver_id"] = "D99999"

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Driver reference not found"
    )

    assert result["summary"]["missing_driver_references"] == 1


def test_customer_and_driver_reference_missing(ride_inputs):

    ride_inputs["df"].loc[0, "customer_id"] = "C999999"

    ride_inputs["df"].loc[0, "driver_id"] = "D99999"

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    reason = quarantined.loc[0, "rejection_reason"]

    assert "Customer reference not found" in reason

    assert "Driver reference not found" in reason


# =========================================================
# 11. RIDE TIMESTAMP VALIDATION
# =========================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "invalid",
        "2025-02-30T10:30:00",
        "2025-13-01T10:30:00",
    ]
)
def test_invalid_ride_timestamp(ride_inputs, value):

    ride_inputs["df"].loc[0, "requested_at"] = value

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Missing or invalid ride timestamp"
    )


# =========================================================
# 12. UNSUPPORTED RIDE STATUS
# =========================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "Pending",
        "Unknown",
        "Invalid",
    ]
)
def test_invalid_ride_status(ride_inputs, value):

    ride_inputs["df"].loc[0, "status"] = value

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Missing or unsupported ride status"
    )


# =========================================================
# 13. DISTANCE VALIDATION
# =========================================================

@pytest.mark.parametrize(
    "value",
    [-1, -10.5, -100]
)
def test_negative_ride_distance(ride_inputs, value):

    ride_inputs["df"].loc[0, "distance_km"] = value

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Negative ride distance"
    )


def test_missing_completed_distance(ride_inputs):

    ride_inputs["df"].loc[0, "distance_km"] = None

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert len(accepted) == 3

    assert result["quarantined"].empty

    assert accepted.loc[0, "has_warning"]

    assert (
        accepted.loc[0, "warning_reason"]
        == "Completed ride missing distance"
    )

    assert pd.isna(accepted.loc[0, "distance_km"])


def test_cancelled_ride_missing_distance_allowed(ride_inputs):

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert pd.isna(accepted.loc[2, "distance_km"])

    assert not accepted.loc[2, "has_warning"]


# =========================================================
# 14. DURATION VALIDATION
# =========================================================

@pytest.mark.parametrize(
    "value",
    [0, -1, -30]
)
def test_invalid_ride_duration(ride_inputs, value):

    ride_inputs["df"].loc[0, "duration_min"] = value

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Invalid ride duration"
    )


def test_missing_completed_duration(ride_inputs):

    ride_inputs["df"].loc[0, "duration_min"] = None

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Missing completed ride duration"
    )


@pytest.mark.parametrize(
    "duration, expected_warning",
    [
        (60, ""),
        (120, ""),
        (121, "Long ride duration"),
        (180, "Long ride duration"),
        (240, "Long ride duration"),
        (241, "Extreme ride duration"),
        (300, "Extreme ride duration"),
        (5900, "Extreme ride duration"),
    ]
)
def test_duration_warning_boundaries(
    ride_inputs,
    duration,
    expected_warning
):

    ride_inputs["df"].loc[0, "duration_min"] = duration

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert result["quarantined"].empty

    assert (
        accepted.loc[0, "warning_reason"]
        == expected_warning
    )


# =========================================================
# 15. RATING VALIDATION
# =========================================================

@pytest.mark.parametrize(
    "value",
    [0, -1, 6, 10]
)
def test_invalid_ride_rating(ride_inputs, value):

    ride_inputs["df"].loc[0, "rating"] = value

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Rating outside allowed range"
    )


@pytest.mark.parametrize(
    "value",
    [1, 3, 5, None]
)
def test_acceptable_ride_rating(ride_inputs, value):

    ride_inputs["df"].loc[0, "rating"] = value

    result = transform_rides(**ride_inputs)

    assert result["quarantined"].empty


# =========================================================
# 16. FARE VALIDATION
# =========================================================

def test_missing_completed_fare(ride_inputs):

    ride_inputs["df"].loc[0, "fare"] = None

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Missing completed ride fare"
    )


@pytest.mark.parametrize(
    "value",
    [0, -100, -250.50]
)
def test_nonpositive_completed_fare(ride_inputs, value):

    ride_inputs["df"].loc[0, "fare"] = value

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Nonpositive completed ride fare"
    )


def test_ride_fare_decimal_conversion(ride_inputs):

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert isinstance(accepted.loc[0, "fare"], Decimal)

    assert accepted.loc[0, "fare"] == Decimal("250.50")


def test_cancelled_ride_missing_values_allowed(ride_inputs):

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    cancelled = accepted.loc[2]

    assert pd.isna(cancelled["fare"])

    assert pd.isna(cancelled["distance_km"])

    assert pd.isna(cancelled["duration_min"])

    assert pd.isna(cancelled["rating"])

    assert cancelled["rejection_reason"] == ""

    assert not cancelled["has_warning"]


# =========================================================
# 17. CUSTOMER AND DRIVER DATE RELATIONSHIPS
# =========================================================

def test_ride_before_customer_signup(ride_inputs):

    ride_inputs["customers"].loc[0, "signup_date"] = (
        pd.Timestamp("2025-06-01")
    )

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert accepted.loc[0, "has_warning"]

    assert (
        accepted.loc[0, "warning_reason"]
        == "Ride before customer signup"
    )

    assert result["summary"]["rides_before_customer_signup"] == 1


def test_ride_before_driver_joining(ride_inputs):

    ride_inputs["drivers"].loc[0, "join_date"] = (
        pd.Timestamp("2025-06-01")
    )

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert accepted.loc[0, "has_warning"]

    assert (
        accepted.loc[0, "warning_reason"]
        == "Ride before driver joining"
    )

    assert result["summary"]["rides_before_driver_joining"] == 1


def test_ride_on_signup_and_join_date(ride_inputs):

    ride_inputs["customers"].loc[0, "signup_date"] = (
        pd.Timestamp("2025-01-15")
    )

    ride_inputs["drivers"].loc[0, "join_date"] = (
        pd.Timestamp("2025-01-15")
    )

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert not accepted.loc[0, "has_warning"]

    assert result["quarantined"].empty


# =========================================================
# 18. PAYMENT RELATIONSHIPS
# =========================================================

def test_completed_ride_without_payment(ride_inputs):

    ride_inputs["payments"] = pd.DataFrame({
        "ride_id": ["R0000002"]
    })

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert accepted.loc[0, "has_warning"]

    assert (
        accepted.loc[0, "warning_reason"]
        == "Completed ride without payment attempt"
    )

    assert result["summary"]["completed_without_payment"] == 1


def test_cancelled_ride_with_payment(ride_inputs):

    ride_inputs["payments"] = pd.DataFrame({
        "ride_id": [
            "R0000001",
            "R0000002",
            "R0000003",
        ]
    })

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert accepted.loc[2, "has_warning"]

    assert (
        accepted.loc[2, "warning_reason"]
        == "Cancelled ride with payment attempt"
    )

    assert result["summary"]["cancelled_with_payment"] == 1


# =========================================================
# 19. DERIVED COLUMNS
# =========================================================

def test_ride_date_features(ride_inputs):

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert accepted.loc[0, "ride_year"] == 2025

    assert accepted.loc[0, "ride_month"] == 1

    assert accepted.loc[0, "ride_hour"] == 10

    assert accepted.loc[0, "ride_date"] == pd.Timestamp(
        "2025-01-15"
    )


def test_ride_status_indicators(ride_inputs):

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    assert accepted["is_completed"].tolist() == [
        True, True, False
    ]

    assert accepted["is_cancelled"].tolist() == [
        False, False, True
    ]

    assert (
        accepted["is_completed"]
        ^ accepted["is_cancelled"]
    ).all()


# =========================================================
# 20. MULTIPLE BUSINESS RULE VIOLATIONS
# =========================================================

def test_multiple_ride_rejections(ride_inputs):

    ride_inputs["df"].loc[0, "customer_id"] = "C999999"

    ride_inputs["df"].loc[0, "distance_km"] = -10

    ride_inputs["df"].loc[0, "duration_min"] = -5

    ride_inputs["df"].loc[0, "rating"] = 8

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    reason = quarantined.loc[0, "rejection_reason"]

    assert "Customer reference not found" in reason

    assert "Negative ride distance" in reason

    assert "Invalid ride duration" in reason

    assert "Rating outside allowed range" in reason


def test_multiple_ride_warnings(ride_inputs):

    ride_inputs["df"].loc[0, "distance_km"] = None

    ride_inputs["df"].loc[0, "duration_min"] = 300

    ride_inputs["customers"].loc[0, "signup_date"] = (
        pd.Timestamp("2025-06-01")
    )

    result = transform_rides(**ride_inputs)

    accepted = result["accepted"]

    warning = accepted.loc[0, "warning_reason"]

    assert "Completed ride missing distance" in warning

    assert "Extreme ride duration" in warning

    assert "Ride before customer signup" in warning

    assert result["summary"]["accepted_with_warnings"] == 1

    assert result["quarantined"].empty


def test_ride_rejection_and_warning(ride_inputs):

    ride_inputs["df"].loc[0, "distance_km"] = -10

    ride_inputs["df"].loc[0, "duration_min"] = 300

    result = transform_rides(**ride_inputs)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert quarantined.loc[0, "has_warning"]

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Negative ride distance"
    )

    assert (
        quarantined.loc[0, "warning_reason"]
        == "Extreme ride duration"
    )


# =========================================================
# 21. SCHEMA AND ERROR HANDLING
# =========================================================

@pytest.mark.parametrize(
    "column",
    [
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
    ]
)
def test_missing_ride_column(ride_inputs, column):

    ride_inputs["df"] = ride_inputs["df"].drop(
        columns=[column]
    )

    with pytest.raises(
        ValueError,
        match="Missing ride columns"
    ):

        transform_rides(**ride_inputs)


def test_empty_ride_dataset(ride_inputs):

    ride_inputs["df"] = ride_inputs["df"].iloc[0:0]

    with pytest.raises(
        ValueError,
        match="Ride dataset contains no records"
    ):

        transform_rides(**ride_inputs)


@pytest.mark.parametrize(
    "dataset",
    ["customers", "drivers"]
)
def test_empty_ride_lookup(ride_inputs, dataset):

    ride_inputs[dataset] = ride_inputs[dataset].iloc[0:0]

    with pytest.raises(
        ValueError,
        match="Customer or driver lookup dataset is empty"
    ):

        transform_rides(**ride_inputs)


def test_duplicate_customer_lookup(ride_inputs):

    ride_inputs["customers"].loc[1, "customer_id"] = (
        "C000001"
    )

    with pytest.raises(
        ValueError,
        match="Customer lookup IDs must be unique"
    ):

        transform_rides(**ride_inputs)


def test_duplicate_driver_lookup(ride_inputs):

    ride_inputs["drivers"].loc[1, "driver_id"] = (
        "D00001"
    )

    with pytest.raises(
        ValueError,
        match="Driver lookup IDs must be unique"
    ):

        transform_rides(**ride_inputs)


# =========================================================
# 22. RECORD ACCOUNTING AND DATA PRESERVATION
# =========================================================

def test_ride_record_accounting(ride_inputs):

    df = ride_inputs["df"]

    df.loc[0, "distance_km"] = -10

    df.loc[1, "duration_min"] = 300

    ride_inputs["df"] = pd.concat(
        [df, df.iloc[[2]]],
        ignore_index=True
    )

    result = transform_rides(**ride_inputs)

    summary = result["summary"]

    assert summary["raw_records"] == 4

    assert summary["duplicates_removed"] == 1

    assert summary["accepted_records"] == 2

    assert summary["quarantined_records"] == 1

    assert summary["accepted_with_warnings"] == 1

    assert (
        summary["duplicates_removed"]
        + summary["accepted_records"]
        + summary["quarantined_records"]
        == summary["raw_records"]
    )


def test_ride_inputs_unchanged(ride_inputs):

    originals = {}

    for name, df in ride_inputs.items():

        originals[name] = df.copy(deep=True)

    transform_rides(**ride_inputs)

    for name, df in ride_inputs.items():

        pd.testing.assert_frame_equal(
            df,
            originals[name]
        )


def test_ride_repeatable_results(ride_inputs):

    first_result = transform_rides(**ride_inputs)

    second_result = transform_rides(**ride_inputs)

    pd.testing.assert_frame_equal(
        first_result["accepted"],
        second_result["accepted"]
    )

    pd.testing.assert_frame_equal(
        first_result["quarantined"],
        second_result["quarantined"]
    )