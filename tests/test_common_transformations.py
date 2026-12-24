"""Unit tests for reusable transformation functions."""

from decimal import Decimal

import pandas as pd
import pytest

from src.transformation.common_transformations import (
    remove_exact_duplicates,
    standardize_missing_values,
    clean_text,
    standardize_city,
    standardize_category,
    convert_datetime,
    convert_numeric,
    convert_currency,
    add_date_features,
    validate_identifier,
    add_issue,
    split_records,
)


# =========================================================
# 1. EXACT DUPLICATE REMOVAL
# =========================================================

def test_remove_exact_duplicates():

    df = pd.DataFrame({
        "id": ["C001", "C002", "C001"],
        "name": ["Rahul", "Priya", "Rahul"]
    })

    cleaned, duplicate_count = remove_exact_duplicates(df)

    assert len(cleaned) == 2
    assert duplicate_count == 1
    assert cleaned["id"].tolist() == ["C001", "C002"]
    assert cleaned.index.tolist() == [0, 1]


def test_no_duplicates():

    df = pd.DataFrame({
        "id": ["C001", "C002", "C003"]
    })

    cleaned, duplicate_count = remove_exact_duplicates(df)

    assert len(cleaned) == 3
    assert duplicate_count == 0


def test_duplicate_removal_preserves_original():

    df = pd.DataFrame({
        "id": ["C001", "C001", "C002"]
    })

    original = df.copy(deep=True)

    remove_exact_duplicates(df)

    pd.testing.assert_frame_equal(df, original)


def test_conflicting_records_preserved():

    df = pd.DataFrame({
        "id": ["C001", "C001"],
        "city": ["Surat", "Mumbai"]
    })

    cleaned, duplicate_count = remove_exact_duplicates(df)

    assert len(cleaned) == 2
    assert duplicate_count == 0


def test_empty_dataframe_duplicate_removal():

    df = pd.DataFrame(columns=["id", "name"])

    cleaned, duplicate_count = remove_exact_duplicates(df)

    assert cleaned.empty
    assert duplicate_count == 0


# =========================================================
# 2. MISSING VALUE STANDARDIZATION
# =========================================================

@pytest.mark.parametrize(
    "value",
    [
        None,
        pd.NA,
        float("nan"),
        "",
        "   ",
        "NULL",
        "null",
        "None",
        "NaN",
        "N/A",
        "NA",
        "  NULL  ",
    ]
)
def test_missing_value_standardization(value):

    data = pd.Series([value])

    result = standardize_missing_values(data)

    assert pd.isna(result.iloc[0])


def test_valid_text_preserved():

    data = pd.Series([" Surat ", "Delhi", "Mumbai"])

    result = standardize_missing_values(data)

    assert result.tolist() == [
        " Surat ",
        "Delhi",
        "Mumbai"
    ]


# =========================================================
# 3. TEXT CLEANING
# =========================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("  Rahul  ", "Rahul"),
        ("Rahul    Shah", "Rahul Shah"),
        ("  Rahul   Shah  ", "Rahul Shah"),
        ("Surat", "Surat"),
        ("Rahul\tShah", "Rahul Shah"),
        ("Rahul\nShah", "Rahul Shah"),
    ]
)
def test_clean_text(value, expected):

    data = pd.Series([value])

    result = clean_text(data)

    assert result.iloc[0] == expected


def test_clean_text_preserves_missing():

    data = pd.Series([None, "", "NULL"])

    result = clean_text(data)

    assert result.isna().all()


# =========================================================
# 4. CITY STANDARDIZATION
# =========================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("surat", "Surat"),
        ("DELHI", "Delhi"),
        ("  mumbai  ", "Mumbai"),
        ("ahmedabad", "Ahmedabad"),
        ("new   delhi", "New Delhi"),
        (None, "Unknown"),
        ("", "Unknown"),
    ]
)
def test_standardize_city(value, expected):

    data = pd.Series([value])

    result = standardize_city(data)

    assert result.iloc[0] == expected


def test_city_custom_fill_value():

    data = pd.Series([None])

    result = standardize_city(
        data,
        fill_value="Not Available"
    )

    assert result.iloc[0] == "Not Available"


def test_city_without_fill_value():

    data = pd.Series([None])

    result = standardize_city(
        data,
        fill_value=None
    )

    assert pd.isna(result.iloc[0])


# =========================================================
# 5. CATEGORY STANDARDIZATION
# =========================================================

def test_vehicle_category_mapping():

    data = pd.Series([
        " SUV ",
        "suv",
        "BIKE",
        "sedan",
        None
    ])

    mapping = {
        "suv": "SUV",
        "bike": "Bike",
        "sedan": "Sedan",
    }

    result = standardize_category(
        data,
        mapping,
        fill_value="Unknown"
    )

    assert result.tolist() == [
        "SUV",
        "SUV",
        "Bike",
        "Sedan",
        "Unknown"
    ]


def test_payment_category_mapping():

    data = pd.Series(["upi", "CASH", " Card "])

    mapping = {
        "upi": "UPI",
        "cash": "Cash",
        "card": "Card",
    }

    result = standardize_category(data, mapping)

    assert result.tolist() == [
        "UPI",
        "Cash",
        "Card"
    ]


def test_unmapped_category_preserved():

    data = pd.Series(["Truck"])

    mapping = {
        "bike": "Bike",
        "suv": "SUV",
    }

    result = standardize_category(data, mapping)

    assert result.iloc[0] == "truck"


def test_missing_category_preserved():

    data = pd.Series([None])

    result = standardize_category(
        data,
        {"upi": "UPI"}
    )

    assert pd.isna(result.iloc[0])


# =========================================================
# 6. DATETIME CONVERSION
# =========================================================

def test_valid_date_conversion():

    data = pd.Series(["2025-01-15"])

    result = convert_datetime(
        data,
        "%Y-%m-%d"
    )

    assert result.iloc[0] == pd.Timestamp("2025-01-15")

    assert pd.api.types.is_datetime64_any_dtype(result)


def test_valid_timestamp_conversion():

    data = pd.Series(["2025-03-15T14:35:20"])

    result = convert_datetime(
        data,
        "%Y-%m-%dT%H:%M:%S"
    )

    assert result.iloc[0] == pd.Timestamp(
        "2025-03-15 14:35:20"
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
def test_invalid_date_conversion(value):

    data = pd.Series([value])

    result = convert_datetime(
        data,
        "%Y-%m-%d"
    )

    assert pd.isna(result.iloc[0])


# =========================================================
# 7. NUMERIC CONVERSION
# =========================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("100", 100),
        ("25.50", 25.50),
        ("-30", -30),
        ("0", 0),
        (" 150 ", 150),
    ]
)
def test_numeric_conversion(value, expected):

    data = pd.Series([value])

    result = convert_numeric(data)

    assert result.iloc[0] == expected


@pytest.mark.parametrize(
    "value",
    [
        "abc",
        "inf",
        "-inf",
        "",
        None,
    ]
)
def test_invalid_numeric_conversion(value):

    data = pd.Series([value])

    result = convert_numeric(data)

    assert pd.isna(result.iloc[0])


# =========================================================
# 8. CURRENCY CONVERSION
# =========================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("100", Decimal("100.00")),
        ("150.5", Decimal("150.50")),
        ("150.124", Decimal("150.12")),
        ("150.125", Decimal("150.13")),
        ("-250", Decimal("-250.00")),
        ("0", Decimal("0.00")),
    ]
)
def test_currency_conversion(value, expected):

    data = pd.Series([value])

    result = convert_currency(data)

    assert isinstance(result.iloc[0], Decimal)

    assert result.iloc[0] == expected

    assert result.iloc[0].as_tuple().exponent == -2


@pytest.mark.parametrize(
    "value",
    [
        "abc",
        "Infinity",
        "-Infinity",
        "NaN",
        "",
        None,
    ]
)
def test_invalid_currency_conversion(value):

    data = pd.Series([value])

    result = convert_currency(data)

    assert pd.isna(result.iloc[0])


# =========================================================
# 9. DERIVED DATE FEATURES
# =========================================================

def test_add_date_features():

    df = pd.DataFrame({
        "requested_at": pd.to_datetime([
            "2025-03-15 14:35:20"
        ])
    })

    result = add_date_features(
        df,
        date_column="requested_at",
        prefix="ride",
        include_hour=True,
        include_date=True
    )

    assert result.loc[0, "ride_year"] == 2025
    assert result.loc[0, "ride_month"] == 3
    assert result.loc[0, "ride_hour"] == 14

    assert result.loc[0, "ride_date"] == pd.Timestamp(
        "2025-03-15"
    )


def test_default_date_features():

    df = pd.DataFrame({
        "signup_date": pd.to_datetime([
            "2025-01-15"
        ])
    })

    result = add_date_features(
        df,
        "signup_date",
        "signup"
    )

    assert "signup_year" in result.columns
    assert "signup_month" in result.columns
    assert "signup_hour" not in result.columns

    assert len(result.columns) == 3


def test_missing_date_features():

    df = pd.DataFrame({
        "requested_at": pd.to_datetime([None])
    })

    result = add_date_features(
        df,
        "requested_at",
        "ride",
        include_hour=True,
        include_date=True
    )

    assert pd.isna(result.loc[0, "ride_year"])
    assert pd.isna(result.loc[0, "ride_month"])
    assert pd.isna(result.loc[0, "ride_hour"])
    assert pd.isna(result.loc[0, "ride_date"])


def test_invalid_date_column_type():

    df = pd.DataFrame({
        "signup_date": ["2025-01-15"]
    })

    with pytest.raises(
        TypeError,
        match="must be a datetime column"
    ):

        add_date_features(
            df,
            "signup_date",
            "signup"
        )


def test_date_features_preserve_original():

    df = pd.DataFrame({
        "signup_date": pd.to_datetime([
            "2025-01-15"
        ])
    })

    original = df.copy(deep=True)

    add_date_features(
        df,
        "signup_date",
        "signup"
    )

    pd.testing.assert_frame_equal(df, original)


# =========================================================
# 10. IDENTIFIER VALIDATION
# =========================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("C000001", True),
        ("C123456", True),
        ("C123", False),
        ("A000001", False),
        ("C0000001", False),
        ("c000001", False),
        ("", False),
        (None, False),
    ]
)
def test_customer_identifier(value, expected):

    data = pd.Series([value])

    result = validate_identifier(
        data,
        r"C[0-9]{6}"
    )

    assert bool(result.iloc[0]) == expected


def test_ride_identifier():

    data = pd.Series([
        "R0000001",
        "R123",
        "D0000001"
    ])

    result = validate_identifier(
        data,
        r"R[0-9]{7}"
    )

    assert result.tolist() == [True, False, False]


# =========================================================
# 11. ISSUE HANDLING
# =========================================================

def test_add_first_issue():

    issues = pd.Series(
        ["", "", ""],
        dtype="string"
    )

    condition = pd.Series([
        False, True, False
    ])

    result = add_issue(
        issues,
        condition,
        "Negative distance"
    )

    assert result.tolist() == [
        "",
        "Negative distance",
        ""
    ]


def test_add_multiple_issues():

    issues = pd.Series(
        ["", "", ""],
        dtype="string"
    )

    issues = add_issue(
        issues,
        pd.Series([False, True, True]),
        "Negative distance"
    )

    issues = add_issue(
        issues,
        pd.Series([False, False, True]),
        "Invalid duration"
    )

    assert issues.tolist() == [
        "",
        "Negative distance",
        "Negative distance | Invalid duration"
    ]


def test_add_issue_no_violation():

    issues = pd.Series(
        ["", "", ""],
        dtype="string"
    )

    result = add_issue(
        issues,
        pd.Series([False, False, False]),
        "Invalid record"
    )

    assert result.eq("").all()


def test_add_issue_missing_condition():

    issues = pd.Series(
        ["", "", ""],
        dtype="string"
    )

    condition = pd.Series(
        [True, pd.NA, False],
        dtype="boolean"
    )

    result = add_issue(
        issues,
        condition,
        "Invalid record"
    )

    assert result.tolist() == [
        "Invalid record",
        "",
        ""
    ]


def test_add_issue_index_mismatch():

    issues = pd.Series(
        ["", ""],
        index=[0, 1],
        dtype="string"
    )

    condition = pd.Series(
        [True, False],
        index=[1, 2]
    )

    with pytest.raises(
        ValueError,
        match="indexes must match"
    ):

        add_issue(
            issues,
            condition,
            "Invalid record"
        )


def test_add_issue_preserves_original():

    issues = pd.Series(
        ["", ""],
        dtype="string"
    )

    original = issues.copy()

    add_issue(
        issues,
        pd.Series([True, False]),
        "Invalid distance"
    )

    pd.testing.assert_series_equal(
        issues,
        original
    )


# =========================================================
# 12. RECORD SEPARATION
# =========================================================

def test_split_records():

    df = pd.DataFrame({
        "id": ["R1", "R2", "R3", "R4"]
    })

    reasons = pd.Series([
        "",
        "Negative distance",
        "",
        "Invalid duration"
    ])

    warnings = pd.Series([
        "",
        "",
        "Extreme duration",
        "Missing distance"
    ])

    accepted, quarantined = split_records(
        df,
        reasons,
        warnings
    )

    assert len(accepted) == 2
    assert len(quarantined) == 2

    assert accepted["id"].tolist() == ["R1", "R3"]

    assert quarantined["id"].tolist() == ["R2", "R4"]

    assert accepted["has_warning"].sum() == 1

    assert quarantined["has_warning"].sum() == 1

    assert len(accepted) + len(quarantined) == len(df)


def test_split_all_accepted():

    df = pd.DataFrame({
        "id": ["R1", "R2"]
    })

    reasons = pd.Series(["", ""])

    warnings = pd.Series(["", ""])

    accepted, quarantined = split_records(
        df,
        reasons,
        warnings
    )

    assert len(accepted) == 2
    assert quarantined.empty


def test_split_all_quarantined():

    df = pd.DataFrame({
        "id": ["R1", "R2"]
    })

    reasons = pd.Series([
        "Invalid ID",
        "Negative distance"
    ])

    warnings = pd.Series(["", ""])

    accepted, quarantined = split_records(
        df,
        reasons,
        warnings
    )

    assert accepted.empty
    assert len(quarantined) == 2


def test_split_warning_only_records():

    df = pd.DataFrame({
        "id": ["R1", "R2"]
    })

    reasons = pd.Series(["", ""])

    warnings = pd.Series([
        "Long duration",
        "Missing city"
    ])

    accepted, quarantined = split_records(
        df,
        reasons,
        warnings
    )

    assert len(accepted) == 2
    assert quarantined.empty
    assert accepted["has_warning"].all()


def test_split_rejection_index_mismatch():

    df = pd.DataFrame({
        "id": ["R1", "R2"]
    })

    reasons = pd.Series(
        ["", ""],
        index=[1, 2]
    )

    warnings = pd.Series(["", ""])

    with pytest.raises(
        ValueError,
        match="Rejection reason index"
    ):

        split_records(
            df,
            reasons,
            warnings
        )


def test_split_warning_index_mismatch():

    df = pd.DataFrame({
        "id": ["R1", "R2"]
    })

    reasons = pd.Series(["", ""])

    warnings = pd.Series(
        ["", ""],
        index=[1, 2]
    )

    with pytest.raises(
        ValueError,
        match="Warning reason index"
    ):

        split_records(
            df,
            reasons,
            warnings
        )


def test_split_preserves_original_dataframe():

    df = pd.DataFrame({
        "id": ["R1", "R2"]
    })

    original = df.copy(deep=True)

    reasons = pd.Series(["", "Invalid ID"])

    warnings = pd.Series(["Warning", ""])

    split_records(
        df,
        reasons,
        warnings
    )

    pd.testing.assert_frame_equal(
        df,
        original
    )