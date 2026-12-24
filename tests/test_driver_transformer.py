"""Unit tests for driver transformation."""

import pandas as pd
import pytest

from src.transformation.driver_transformer import (
    transform_drivers,
)


# =========================================================
# 1. REUSABLE SAMPLE DRIVER DATA
# =========================================================

@pytest.fixture
def driver_data():

    return pd.DataFrame({
        "driver_id": [
            "D00001",
            "D00002",
            "D00003",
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
        "vehicle_type": [
            " suv ",
            "BIKE",
            "sedan",
        ],
        "join_date": [
            "2024-01-15",
            "2024-02-20",
            "2025-03-10",
        ],
    })


# =========================================================
# 2. SUCCESSFUL TRANSFORMATION
# =========================================================

def test_valid_driver_transformation(driver_data):

    result = transform_drivers(driver_data)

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
# 3. TEXT STANDARDIZATION
# =========================================================

def test_driver_name_cleaning(driver_data):

    result = transform_drivers(driver_data)

    accepted = result["accepted"]

    assert accepted.loc[0, "name"] == "Rahul Shah"


def test_driver_city_standardization(driver_data):

    result = transform_drivers(driver_data)

    accepted = result["accepted"]

    assert accepted["city"].tolist() == [
        "Surat",
        "Delhi",
        "Mumbai",
    ]


def test_driver_id_whitespace(driver_data):

    driver_data.loc[0, "driver_id"] = " D00001 "

    result = transform_drivers(driver_data)

    accepted = result["accepted"]

    assert accepted.loc[0, "driver_id"] == "D00001"

    assert result["quarantined"].empty


# =========================================================
# 4. VEHICLE TYPE STANDARDIZATION
# =========================================================

@pytest.mark.parametrize(
    "value, expected",
    [
        ("SUV", "SUV"),
        ("suv", "SUV"),
        (" SuV ", "SUV"),
        ("BIKE", "Bike"),
        ("bike", "Bike"),
        ("SEDAN", "Sedan"),
        (" auto ", "Auto"),
        ("HATCHBACK", "Hatchback"),
    ]
)
def test_vehicle_type_standardization(
    driver_data,
    value,
    expected
):

    driver_data.loc[0, "vehicle_type"] = value

    result = transform_drivers(driver_data)

    accepted = result["accepted"]

    assert accepted.loc[0, "vehicle_type"] == expected

    assert result["quarantined"].empty


# =========================================================
# 5. MISSING CITY AND VEHICLE HANDLING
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
def test_missing_driver_city(driver_data, value):

    driver_data.loc[0, "city"] = value

    result = transform_drivers(driver_data)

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
def test_missing_vehicle_type(driver_data, value):

    driver_data.loc[0, "vehicle_type"] = value

    result = transform_drivers(driver_data)

    accepted = result["accepted"]

    assert len(accepted) == 3

    assert accepted.loc[0, "vehicle_type"] == "Unknown"

    assert accepted.loc[0, "has_warning"]

    assert (
        accepted.loc[0, "warning_reason"]
        == "Missing vehicle type replaced with Unknown"
    )

    assert (
        result["summary"]["missing_vehicles_replaced"] == 1
    )

    assert result["quarantined"].empty


# =========================================================
# 6. UNSUPPORTED VEHICLE TYPES
# =========================================================

@pytest.mark.parametrize(
    "value",
    [
        "Truck",
        "Bus",
        "Train",
        "Invalid",
    ]
)
def test_unsupported_vehicle_type(driver_data, value):

    driver_data.loc[0, "vehicle_type"] = value

    result = transform_drivers(driver_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert len(result["accepted"]) == 2

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Unsupported vehicle type"
    )


# =========================================================
# 7. DUPLICATE HANDLING
# =========================================================

def test_exact_driver_duplicate(driver_data):

    duplicated_data = pd.concat(
        [
            driver_data,
            driver_data.iloc[[0]]
        ],
        ignore_index=True
    )

    result = transform_drivers(duplicated_data)

    assert result["summary"]["raw_records"] == 4

    assert result["summary"]["duplicates_removed"] == 1

    assert len(result["accepted"]) == 3

    assert result["quarantined"].empty


def test_conflicting_driver_ids(driver_data):

    driver_data.loc[1, "driver_id"] = "D00001"

    result = transform_drivers(driver_data)

    accepted = result["accepted"]

    quarantined = result["quarantined"]

    assert len(accepted) == 1

    assert len(quarantined) == 2

    assert quarantined["rejection_reason"].eq(
        "Repeated driver ID after deduplication"
    ).all()


# =========================================================
# 8. DRIVER IDENTIFIER VALIDATION
# =========================================================

@pytest.mark.parametrize(
    "value, expected_reason",
    [
        (None, "Missing driver ID"),
        ("", "Missing driver ID"),
        ("D123", "Invalid driver ID format"),
        ("C00001", "Invalid driver ID format"),
        ("d00001", "Invalid driver ID format"),
        ("123456", "Invalid driver ID format"),
        ("D000001", "Invalid driver ID format"),
    ]
)
def test_invalid_driver_id(
    driver_data,
    value,
    expected_reason
):

    driver_data.loc[0, "driver_id"] = value

    result = transform_drivers(driver_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert len(result["accepted"]) == 2

    assert (
        quarantined.loc[0, "rejection_reason"]
        == expected_reason
    )


# =========================================================
# 9. MISSING DRIVER NAME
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
def test_missing_driver_name(driver_data, value):

    driver_data.loc[0, "name"] = value

    result = transform_drivers(driver_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Missing driver name"
    )


# =========================================================
# 10. JOIN DATE VALIDATION
# =========================================================

def test_driver_join_date_conversion(driver_data):

    result = transform_drivers(driver_data)

    accepted = result["accepted"]

    assert pd.api.types.is_datetime64_any_dtype(
        accepted["join_date"]
    )

    assert accepted.loc[0, "join_date"] == pd.Timestamp(
        "2024-01-15"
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
def test_invalid_driver_join_date(driver_data, value):

    driver_data.loc[0, "join_date"] = value

    result = transform_drivers(driver_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Missing or invalid join date"
    )


def test_future_driver_join_date(driver_data):

    tomorrow = (
        pd.Timestamp.today().normalize()
        + pd.Timedelta(days=1)
    )

    driver_data.loc[0, "join_date"] = (
        tomorrow.strftime("%Y-%m-%d")
    )

    result = transform_drivers(driver_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Future join date"
    )


# =========================================================
# 11. DERIVED COLUMN VERIFICATION
# =========================================================

def test_driver_derived_columns(driver_data):

    result = transform_drivers(driver_data)

    accepted = result["accepted"]

    assert "join_year" in accepted.columns

    assert "join_month" in accepted.columns

    assert accepted["join_year"].tolist() == [
        2024, 2024, 2025
    ]

    assert accepted["join_month"].tolist() == [
        1, 2, 3
    ]

    assert str(accepted["join_year"].dtype) == "Int16"

    assert str(accepted["join_month"].dtype) == "Int8"


# =========================================================
# 12. MULTIPLE WARNINGS AND REJECTIONS
# =========================================================

def test_multiple_driver_warnings(driver_data):

    driver_data.loc[0, "city"] = ""

    driver_data.loc[0, "vehicle_type"] = ""

    result = transform_drivers(driver_data)

    accepted = result["accepted"]

    warning = accepted.loc[0, "warning_reason"]

    assert "Missing city replaced with Unknown" in warning

    assert (
        "Missing vehicle type replaced with Unknown"
        in warning
    )

    assert accepted.loc[0, "has_warning"]

    assert result["summary"]["accepted_with_warnings"] == 1

    assert result["summary"]["missing_cities_replaced"] == 1

    assert result["summary"]["missing_vehicles_replaced"] == 1

    assert len(accepted) == 3

    assert result["quarantined"].empty


def test_multiple_driver_rejections(driver_data):

    driver_data.loc[0, "driver_id"] = "INVALID"

    driver_data.loc[0, "name"] = ""

    driver_data.loc[0, "join_date"] = "invalid"

    driver_data.loc[0, "vehicle_type"] = "Truck"

    result = transform_drivers(driver_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    reason = quarantined.loc[0, "rejection_reason"]

    assert "Invalid driver ID format" in reason

    assert "Missing driver name" in reason

    assert "Missing or invalid join date" in reason

    assert "Unsupported vehicle type" in reason


def test_driver_rejection_and_warning(driver_data):

    driver_data.loc[0, "driver_id"] = "INVALID"

    driver_data.loc[0, "city"] = ""

    result = transform_drivers(driver_data)

    quarantined = result["quarantined"]

    assert len(quarantined) == 1

    assert quarantined.loc[0, "has_warning"]

    assert (
        quarantined.loc[0, "warning_reason"]
        == "Missing city replaced with Unknown"
    )

    assert (
        quarantined.loc[0, "rejection_reason"]
        == "Invalid driver ID format"
    )

    assert result["summary"]["accepted_with_warnings"] == 0


# =========================================================
# 13. SCHEMA AND ERROR HANDLING
# =========================================================

@pytest.mark.parametrize(
    "column",
    [
        "driver_id",
        "name",
        "city",
        "vehicle_type",
        "join_date",
    ]
)
def test_missing_driver_column(driver_data, column):

    invalid_df = driver_data.drop(columns=[column])

    with pytest.raises(
        ValueError,
        match="Missing driver columns"
    ):

        transform_drivers(invalid_df)


def test_empty_driver_dataframe(driver_data):

    empty_df = driver_data.iloc[0:0]

    with pytest.raises(
        ValueError,
        match="Driver dataset contains no records"
    ):

        transform_drivers(empty_df)


# =========================================================
# 14. RECORD ACCOUNTING
# =========================================================

def test_driver_record_accounting(driver_data):

    driver_data.loc[1, "name"] = ""

    driver_data.loc[2, "vehicle_type"] = ""

    df = pd.concat(
        [
            driver_data,
            driver_data.iloc[[0]]
        ],
        ignore_index=True
    )

    result = transform_drivers(df)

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


# =========================================================
# 15. DATA PRESERVATION AND REPEATABILITY
# =========================================================

def test_driver_original_dataframe_unchanged(driver_data):

    original = driver_data.copy(deep=True)

    transform_drivers(driver_data)

    pd.testing.assert_frame_equal(
        driver_data,
        original
    )


def test_driver_repeatable_results(driver_data):

    first_result = transform_drivers(driver_data)

    second_result = transform_drivers(driver_data)

    pd.testing.assert_frame_equal(
        first_result["accepted"],
        second_result["accepted"]
    )

    pd.testing.assert_frame_equal(
        first_result["quarantined"],
        second_result["quarantined"]
    )