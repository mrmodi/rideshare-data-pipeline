"""Unit tests for customer transformation."""

import pandas as pd
import pytest

from src.transformation.customer_transformer import (
    transform_customers,
)


# =========================================================
# 1. REUSABLE SAMPLE CUSTOMER DATA
# =========================================================

@pytest.fixture
def customer_data():

    return pd.DataFrame({
        "customer_id": [
            "C000001",
            "C000002",
            "C000003",
        ],
        "name": [
            "  Rahul   Shah ",
            "Priya Patel",
            "Amit Kumar",
        ],
        "city": [
            " surat ",
            "DELHI",
            "Mumbai",
        ],
        "signup_date": [
            "2025-01-15",
            "2025-02-20",
            "2025-03-10",
        ],
    })


# =========================================================
# 2. SUCCESSFUL TRANSFORMATION
# =========================================================

def test_valid_customer_transformation(customer_data):

    result = transform_customers(customer_data)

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


# =========================================================
# 3. CUSTOMER TEXT CLEANING
# =========================================================

def test_customer_name_cleaning(customer_data):

    result = transform_customers(customer_data)

    accepted = result["accepted"]

    assert accepted.loc[0, "name"] == "Rahul Shah"


def test_customer_city_standardization(customer_data):

    result = transform_customers(customer_data)

    accepted = result["accepted"]

    assert accepted["city"].tolist() == [
        "Surat",
        "Delhi",
        "Mumbai",
    ]


def test_customer_id_whitespace(customer_data):

    customer_data.loc[0, "customer_id"] = " C000001 "

    result = transform_customers(customer_data)

    accepted = result["accepted"]

    assert accepted.loc[0, "customer_id"] == "C000001"

    assert result["quarantined"].empty


# =========================================================
# 4. MISSING CITY HANDLING
# =========================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "   ",
        "NULL",
        "N/A",
    ]
)
def test_missing_customer_city(customer_data, value):

    customer_data.loc[0, "city"] = value

    result = transform_customers(customer_data)

    accepted = result["accepted"]

    assert len(accepted) == 3

    assert accepted.loc[0, "city"] == "Unknown"

    assert accepted.loc[0, "has_warning"]

    assert (
        accepted.loc[0, "warning_reason"]
        == "Missing city replaced with Unknown"
    )

    assert result["summary"]["missing_cities_replaced"] == 1

    assert result["quarantined"].empty


# =========================================================
# 5. DUPLICATE HANDLING
# =========================================================

def test_exact_customer_duplicate(customer_data):

    duplicated_data = pd.concat(
        [
            customer_data,
            customer_data.iloc[[0]]
        ],
        ignore_index=True
    )

    result = transform_customers(duplicated_data)

    assert result["summary"]["raw_records"] == 4

    assert result["summary"]["duplicates_removed"] == 1

    assert len(result["accepted"]) == 3

    assert result["quarantined"].empty


def test_conflicting_customer_ids(customer_data):

    customer_data.loc[1, "customer_id"] = "C000001"

    result = transform_customers(customer_data)

    accepted = result["accepted"]

    quarantined = result["quarantined"]

    assert len(accepted) == 1

    assert len(quarantined) == 2

    assert quarantined["rejection_reason"].eq(
        "Repeated customer ID after deduplication"
    ).all()


# =========================================================
# 6. INVALID CUSTOMER IDENTIFIERS
# =========================================================

@pytest.mark.parametrize(
    "value, expected_reason",
    [
        (None, "Missing customer ID"),
        ("", "Missing customer ID"),
        ("C123", "Invalid customer ID format"),
        ("A000001", "Invalid customer ID format"),
        ("c000001", "Invalid customer ID format"),
        ("1234567", "Invalid customer ID format"),
    ]
)
def test_invalid_customer_id(
    customer_data,
    value,
    expected_reason
):

    customer_data.loc[0, "customer_id"] = value

    result = transform_customers(customer_data)

    accepted = result["accepted"]

    quarantined = result["quarantined"]

    assert len(accepted) == 2

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == expected_reason
    )


# =========================================================
# 7. MISSING CUSTOMER NAME
# =========================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        "",
        "   ",
        "NULL",
    ]
)
def test_missing_customer_name(customer_data, value):

    customer_data.loc[0, "name"] = value

    result = transform_customers(customer_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Missing customer name"
    )


# =========================================================
# 8. SIGNUP DATE VALIDATION
# =========================================================

def test_signup_date_conversion(customer_data):

    result = transform_customers(customer_data)

    accepted = result["accepted"]

    assert pd.api.types.is_datetime64_any_dtype(
        accepted["signup_date"]
    )

    assert accepted.loc[0, "signup_date"] == pd.Timestamp(
        "2025-01-15"
    )


@pytest.mark.parametrize(
    "value",
    [
        "2025-02-30",
        "2025-13-01",
        "invalid",
        "",
        None,
    ]
)
def test_invalid_signup_date(customer_data, value):

    customer_data.loc[0, "signup_date"] = value

    result = transform_customers(customer_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Missing or invalid signup date"
    )


def test_future_signup_date(customer_data):

    tomorrow = (
        pd.Timestamp.today().normalize()
        + pd.Timedelta(days=1)
    )

    customer_data.loc[0, "signup_date"] = (
        tomorrow.strftime("%Y-%m-%d")
    )

    result = transform_customers(customer_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Future signup date"
    )


# =========================================================
# 9. DERIVED COLUMN VERIFICATION
# =========================================================

def test_customer_derived_columns(customer_data):

    result = transform_customers(customer_data)

    accepted = result["accepted"]

    assert "signup_year" in accepted.columns

    assert "signup_month" in accepted.columns

    assert accepted["signup_year"].tolist() == [
        2025, 2025, 2025
    ]

    assert accepted["signup_month"].tolist() == [
        1, 2, 3
    ]

    assert str(accepted["signup_year"].dtype) == "Int16"

    assert str(accepted["signup_month"].dtype) == "Int8"


# =========================================================
# 10. MULTIPLE BUSINESS RULE VIOLATIONS
# =========================================================

def test_multiple_customer_issues(customer_data):

    customer_data.loc[0, "customer_id"] = "INVALID"

    customer_data.loc[0, "name"] = ""

    customer_data.loc[0, "signup_date"] = "invalid"

    result = transform_customers(customer_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    reason = quarantined.loc[0, "rejection_reason"]

    assert "Invalid customer ID format" in reason

    assert "Missing customer name" in reason

    assert "Missing or invalid signup date" in reason


def test_customer_rejection_and_warning(customer_data):

    customer_data.loc[0, "customer_id"] = "INVALID"

    customer_data.loc[0, "city"] = ""

    result = transform_customers(customer_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert quarantined.loc[0, "has_warning"]

    assert (
        quarantined.loc[0, "warning_reason"]
        == "Missing city replaced with Unknown"
    )

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Invalid customer ID format"
    )


# =========================================================
# 11. SCHEMA AND ERROR HANDLING
# =========================================================

@pytest.mark.parametrize(
    "column",
    [
        "customer_id",
        "name",
        "city",
        "signup_date",
    ]
)
def test_missing_customer_column(customer_data, column):

    invalid_df = customer_data.drop(columns=[column])

    with pytest.raises(
        ValueError,
        match="Missing customer columns"
    ):

        transform_customers(invalid_df)


def test_empty_customer_dataframe(customer_data):

    empty_df = customer_data.iloc[0:0]

    with pytest.raises(
        ValueError,
        match="Customer dataset contains no records"
    ):

        transform_customers(empty_df)


# =========================================================
# 12. RECORD ACCOUNTING AND DATA PRESERVATION
# =========================================================

def test_customer_record_accounting(customer_data):

    customer_data.loc[1, "name"] = ""

    customer_data.loc[2, "city"] = ""

    df = pd.concat(
        [
            customer_data,
            customer_data.iloc[[0]]
        ],
        ignore_index=True
    )

    result = transform_customers(df)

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


def test_customer_original_dataframe_unchanged(customer_data):

    original = customer_data.copy(deep=True)

    transform_customers(customer_data)

    pd.testing.assert_frame_equal(
        customer_data,
        original
    )


def test_customer_repeatable_results(customer_data):

    first_result = transform_customers(customer_data)

    second_result = transform_customers(customer_data)

    pd.testing.assert_frame_equal(
        first_result["accepted"],
        second_result["accepted"]
    )

    pd.testing.assert_frame_equal(
        first_result["quarantined"],
        second_result["quarantined"]
    )