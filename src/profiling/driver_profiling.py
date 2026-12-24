"""Profile raw driver records before transformation."""

import time

import ijson
import pandas as pd

from src.config.settings import RAW_DRIVERS_FILE

from src.profiling.common_profiling import (
    profile_structure,
    profile_missing_values,
    profile_duplicates,
    profile_identifier,
    profile_text_column,
    profile_categories,
    profile_date_column
)


# ============================================================
# LOAD DRIVER DATA
# ============================================================

def load_drivers():

    """Read raw driver JSON records into a DataFrame."""

    with open(RAW_DRIVERS_FILE, "rb") as file:

        records = ijson.items(file, "item")

        df = pd.DataFrame.from_records(records)

    return df


# ============================================================
# DISPLAY PROFILING RESULTS
# ============================================================

def print_summary(title, results):

    """Display dictionary-based profiling results."""

    print("\n" + "=" * 75)
    print(title)
    print("=" * 75)

    for key, value in results.items():

        print(f"{key:<40} | {value}")


# ============================================================
# DRIVER PROFILING
# ============================================================

def profile_drivers():

    start_time = time.perf_counter()

    df = load_drivers()

    original = df.copy(deep=True)

    # 1. Dataset structure

    structure = profile_structure(df)

    print_summary(
        "DRIVER DATASET STRUCTURE",
        structure
    )

    print("\nFIRST FIVE RECORDS")
    print("-" * 75)

    print(df.head(5).to_string(index=False))

    print("\nLAST FIVE RECORDS")
    print("-" * 75)

    print(df.tail(5).to_string(index=False))


    # 2. Verify expected columns

    expected_columns = {
        "driver_id",
        "name",
        "city",
        "vehicle_type",
        "join_date"
    }

    missing_columns = expected_columns - set(df.columns)

    unexpected_columns = set(df.columns) - expected_columns

    print("\nCOLUMN VERIFICATION")
    print("-" * 75)

    print("Missing columns:", sorted(missing_columns))
    print("Unexpected columns:", sorted(unexpected_columns))

    if missing_columns:

        raise ValueError(
            f"Missing required columns: {sorted(missing_columns)}"
        )


    # 3. Missing value profiling

    missing = profile_missing_values(df)

    print("\n" + "=" * 75)
    print("DRIVER MISSING VALUE PROFILING")
    print("=" * 75)

    print(missing["summary"].to_string(index=False))

    print(
        "\nRows with missing information:",
        missing["rows_with_missing"]
    )

    print(
        "Rows without missing information:",
        missing["rows_without_missing"]
    )


    # 4. Duplicate profiling

    duplicates = profile_duplicates(
        df,
        "driver_id"
    )

    print_summary(
        "DRIVER DUPLICATE PROFILING",
        duplicates
    )


    # 5. Driver ID profiling

    identifier = profile_identifier(
        df,
        "driver_id",
        r"D[0-9]{5}",
        6
    )

    print_summary(
        "DRIVER ID PROFILING",
        identifier
    )


    # 6. Driver name profiling

    names = profile_text_column(
        df,
        "name"
    )

    print_summary(
        "DRIVER NAME PROFILING",
        names
    )


    # 7. City formatting

    city_text = profile_text_column(
        df,
        "city"
    )

    print_summary(
        "DRIVER CITY FORMAT PROFILING",
        city_text
    )


    # 8. City distribution

    cities = profile_categories(
        df,
        "city"
    )

    print("\n" + "=" * 75)
    print("DRIVER CITY DISTRIBUTION")
    print("=" * 75)

    print(
        "Distinct cities before:",
        cities["distinct_before"]
    )

    print(
        "Distinct cities after:",
        cities["distinct_after"]
    )

    print("-" * 75)

    for city, count in cities["frequencies"].items():

        print(f"{city!r:<35} | {count:>10,}")


    # 9. Vehicle type formatting

    vehicle_text = profile_text_column(
        df,
        "vehicle_type"
    )

    print_summary(
        "VEHICLE TYPE FORMAT PROFILING",
        vehicle_text
    )


    # 10. Vehicle type distribution

    vehicles = profile_categories(
        df,
        "vehicle_type"
    )

    print("\n" + "=" * 75)
    print("VEHICLE TYPE DISTRIBUTION")
    print("=" * 75)

    print(
        "Distinct vehicle types before:",
        vehicles["distinct_before"]
    )

    print(
        "Distinct vehicle types after:",
        vehicles["distinct_after"]
    )

    print("-" * 75)

    for vehicle, count in vehicles["frequencies"].items():

        print(f"{vehicle!r:<35} | {count:>10,}")


    # 11. Driver join date profiling

    dates = profile_date_column(
        df,
        "join_date",
        date_format="%Y-%m-%d"
    )

    print_summary(
        "DRIVER JOIN DATE PROFILING",
        dates
    )


    # 12. Dataset integrity verification

    checks = {

        "Expected record count":
            len(df) == 10000,

        "Expected columns":
            set(df.columns) == expected_columns,

        "Missing value accounting":
            (
                missing["rows_with_missing"]
                + missing["rows_without_missing"]
                == len(df)
            ),

        "Duplicate ID accounting":
            (
                duplicates["unique_ids"]
                + duplicates["extra_id_occurrences"]
                + duplicates["missing_id_rows"]
                == len(df)
            ),

        "Original DataFrame unchanged":
            df.equals(original)
    }

    print("\n" + "=" * 75)
    print("DRIVER PROFILING VERIFICATION")
    print("=" * 75)

    for check, passed in checks.items():

        print(
            f"{check:<50} | "
            f"{'PASS' if passed else 'FAIL'}"
        )

    print("-" * 75)

    print(f"Passed checks: {sum(checks.values())}/{len(checks)}")

    print(
        f"Execution time: "
        f"{time.perf_counter() - start_time:.4f} seconds"
    )

    print(
        "Status:",
        "PASSED" if all(checks.values()) else "FAILED"
    )

    print("=" * 75)

    if not all(checks.values()):

        raise ValueError("Driver profiling verification failed")

    return {

        "structure": structure,
        "missing": missing,
        "duplicates": duplicates,
        "identifier": identifier,
        "names": names,
        "city_text": city_text,
        "cities": cities,
        "vehicle_text": vehicle_text,
        "vehicles": vehicles,
        "dates": dates
    }


if __name__ == "__main__":

    driver_profile = profile_drivers()