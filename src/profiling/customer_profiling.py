"""Profile raw customer data before transformation."""

import pandas as pd

from src.config.settings import (
    RAW_CUSTOMERS_FILE,
    DEFAULT_ENCODING
)

df = pd.read_csv(
    RAW_CUSTOMERS_FILE,
    encoding=DEFAULT_ENCODING,
    dtype="string",
    keep_default_na=False
)

#Total number of records
total_records = df.shape[0]

#Total number of columns
total_columns = df.shape[1]

#All column names
column_names = df.columns.tolist()

#Current Pandas data types
data_type = df.dtypes

#First five records
first_records = df.head(5)

#Last five records
last_records = df.tail(5)

#Total memory consumption in MiB
memory_mb = df.memory_usage(deep=True).sum() / (1024 ** 2)


print("=" * 70)
print("CUSTOMER DATA PROFILING - DATASET STRUCTURE")
print("=" * 70)

print(f"Total records: {total_records:,}")
print(f"Total columns: {total_columns}")
print(f"Memory consumption: {memory_mb:.4f} MiB")

print("\nCOLUMN NAMES")
print("-" * 70)

for column in column_names:
    print(column)

print("\nDATA TYPES")
print("-" * 70)
print(data_type)

print("\nFIRST FIVE RECORDS")
print("-" * 70)
print(first_records.to_string(index=False))

print("\nLAST FIVE RECORDS")
print("-" * 70)
print(last_records.to_string(index=False))

print("=" * 70)

def profile_missing_values(df):
    """Profile null, empty, whitespace, and placeholder values per column."""
    MISSING_PLACEHOLDERS = {"null", "none", "nan", "n/a", "na"}

    #basically create an empty table with no column but with index.
    missing_flags = pd.DataFrame(index=df.index)  
    total_rows = len(df)
    results = []   

    for column in df.columns:
        series = df[column]

        # Work on a text copy so .str methods never fail on numbers or dates.
        # The original DataFrame is not changed.
        text = series.astype("string")

        # 1. Actual nulls (NaN, None, pd.NA, NaT)
        is_null = series.isna()

        # 2. Empty strings ("")
        is_empty = text.eq("").fillna(False).astype(bool)

        # 3. Whitespace-only strings (one or more spaces, tabs, etc.)
        is_whitespace = text.str.fullmatch(r"\s+").fillna(False).astype(bool)

        #4. Placeholder words such as "N/A" or "null"
        is_placeholder = (
        text.str.strip().str.lower().isin(MISSING_PLACEHOLDERS)
        ).fillna(False).astype(bool)

        # 5. Total potentially missing: combine with | so a value is counted once
        is_missing = is_null | is_empty | is_whitespace | is_placeholder
        missing_flags[column] = is_missing


        # 6. Missing percentage, rounded to two decimals
        
        missing_count = int(is_missing.sum())
        missing_pct = round(missing_count / total_rows * 100, 2) if total_rows else 0.0

        results.append({
        "Column": column,
        "Null": int(is_null.sum()),
        "Empty": int(is_empty.sum()),
        "Whitespace": int(is_whitespace.sum()),
        "Placeholder": int(is_placeholder.sum()),
        "Total missing": missing_count,
        "Missing %": missing_pct,
        })

        # 7. Rows with at least one potentially missing value
    rows_with_missing = int(missing_flags.any(axis=1).sum())
    rows_without_missing = total_rows - rows_with_missing

    profile = pd.DataFrame(results)
    
    print("Profiling result for", total_rows, "rows\n")
    print(profile.to_string(index=False))
    print("\nRows containing potentially missing information:", rows_with_missing)
    print("Rows without potentially missing information   :", rows_without_missing)   

    return profile

def profile_duplicates(df):

    """Identify exact and conflicting customer duplicates."""

    # Total records
    total_rows = len(df)
       
    # distinct customer IDs
    unique_customer_ids = int(df["customer_id"].nunique(dropna=True))

    # Extra exact duplicate rows
    extra_exact_duplicates = int(df.duplicated().sum())

    #All rows belonging to exact duplicate groups
    exact_duplicate_groups_df = df[df.duplicated(keep=False)]
    exact_duplicate_group_rows = len(exact_duplicate_groups_df)

    #Extra occurrences of customer IDs
    extra_customer_id_occurrences = int(df.duplicated(subset=["customer_id"]).sum())

    #All rows belonging to repeated customer IDs
    repeated_id_rows_df = df[df.duplicated(subset=["customer_id"], keep=False)]
    repeated_id_group_rows = len(repeated_id_rows_df)

    #Number of distinct repeated customer IDs
    distinct_repeated_customer_ids = int(repeated_id_rows_df["customer_id"].nunique(dropna=True))

    #Number of customer IDs with conflicting information
    other_cols = [
    col for col in df.columns
    if col != "customer_id"
    ]

    #Counts distinct values in each remaining column for every repeated customer ID.
    variants_per_id = (
    repeated_id_rows_df
    .groupby("customer_id")[other_cols]    
    .nunique(dropna=False)               
    )

    conflicting_ids = variants_per_id[
    (variants_per_id > 1).any(axis=1)
    ].index

    conflicting_customer_ids_count = len(conflicting_ids)

    #Number of customer IDs having only identical repeated records
    identical_repeated_ids_count = (distinct_repeated_customer_ids- conflicting_customer_ids_count)

    #Exact duplicate percentage
    exact_duplicate_pct = (
        round((extra_exact_duplicates / total_rows) * 100, 2)
        if total_rows > 0
        else 0.0
    )

    # Sample rows (up to 5 each)
    exact_samples = (
    exact_duplicate_groups_df
    .sort_values("customer_id")
    .head(5)
    )

    conflicting_samples = (
    df[df["customer_id"].isin(conflicting_ids)]
    .sort_values("customer_id")
    .head(5)
    )

    summary = {
        "total_records": total_rows,
        "unique_customer_ids": unique_customer_ids,
        "extra_exact_duplicates": extra_exact_duplicates,
        "exact_duplicate_group_rows": exact_duplicate_group_rows,
        "extra_customer_id_occurrences": extra_customer_id_occurrences,
        "repeated_id_group_rows": repeated_id_group_rows,
        "distinct_repeated_customer_ids": distinct_repeated_customer_ids,
        "conflicting_customer_ids": conflicting_customer_ids_count,
        "identical_repeated_ids": identical_repeated_ids_count,
        "exact_duplicate_pct": exact_duplicate_pct,
    }

    for key, value in summary.items():
        print(f"{key}: {value}")

    print("\n--- Sample exact duplicate rows (up to 5) ---")
    print(exact_samples.to_string(index=False) if not exact_samples.empty else "None")

    print("\n--- Sample conflicting duplicate rows (up to 5) ---")
    print(
        conflicting_samples.to_string(index=False)
        if not conflicting_samples.empty
        else "None"
    )

    return {
        "summary": summary,
        "exact_duplicate_samples": exact_samples,
        "conflicting_duplicate_samples": conflicting_samples,
    }

def profile_text_formats(df):

    """Identify customer text and formatting inconsistencies."""

    missing_placeholders = {
        "null", "none", "nan", "n/a", "na"
    }

    # Retrieve original columns
    customer_id = df["customer_id"]
    name = df["name"]
    city = df["city"]

    # Identify non-missing customer IDs
    valid_customer_id = (
        customer_id.notna()
        & customer_id.str.strip().ne("")
        & ~customer_id.str.strip().str.lower().isin(
            missing_placeholders
        )
    )

    # Identify non-missing customer names
    valid_name = (
        name.notna()
        & name.str.strip().ne("")
        & ~name.str.strip().str.lower().isin(
            missing_placeholders
        )
    )

    # Identify non-missing cities
    valid_city = (
        city.notna()
        & city.str.strip().ne("")
        & ~city.str.strip().str.lower().isin(
            missing_placeholders
        )
    )

    # ==========================================
    # CUSTOMER ID FORMAT PROFILING
    # ==========================================

    # 1. Invalid customer ID format
    invalid_customer_id = (
        valid_customer_id
        & ~customer_id.str.fullmatch(r"C[0-9]{6}",na=False))

    # 2. Surrounding whitespace
    customer_id_whitespace = (
        valid_customer_id
        & customer_id.ne(customer_id.str.strip())
    )

    # 3. Incorrect character length
    customer_id_invalid_length = (
        valid_customer_id
        & customer_id.str.len().ne(7)
    )

    # ==========================================
    # CUSTOMER NAME PROFILING
    # ==========================================

    # 4. Leading or trailing whitespace
    name_whitespace = (
        valid_name
        & name.ne(name.str.strip())
    )

    # 5. Multiple consecutive whitespace characters
    name_multiple_spaces = (
        valid_name
        & name.str.contains(
            r"\s{2,}",
            regex=True,
            na=False
        )
    )

    # 6. Names containing digits
    name_contains_digits = (
        valid_name
        & name.str.contains(
            r"[0-9]",
            regex=True,
            na=False
        )
    )

    # 7. Names differing from title case
    name_case_difference = (
        valid_name
        & name.ne(name.str.title())
    )

    # ==========================================
    # CUSTOMER CITY PROFILING
    # ==========================================

    # 8. Leading or trailing whitespace
    city_whitespace = (
        valid_city
        & city.ne(city.str.strip())
    )

    # 9. Multiple consecutive whitespace characters
    city_multiple_spaces = (
        valid_city
        & city.str.contains(
            r"\s{2,}",
            regex=True,
            na=False
        )
    )

    # 10. Cities differing from title case
    city_case_difference = (
        valid_city
        & city.ne(city.str.title())
    )

    # 11. Distinct cities before standardization
    cities_before = int(
        city[valid_city].nunique()
    )

    # 12. Simulate city standardization
    standardized_city = (
        city[valid_city]
        .str.strip()
        .str.replace(r"\s+", " ", regex=True)
        .str.lower()
    )

    cities_after = int(
        standardized_city.nunique()
    )

    # 13. Original city frequency distribution
    city_distribution = (
        city[valid_city]
        .value_counts()
    )

    # ==========================================
    # TEXT FORMAT PROFILING SUMMARY
    # ==========================================

    checks = {
        "Invalid customer ID format": invalid_customer_id,
        "Customer ID surrounding whitespace": customer_id_whitespace,
        "Incorrect customer ID length": customer_id_invalid_length,
        "Name surrounding whitespace": name_whitespace,
        "Name multiple spaces": name_multiple_spaces,
        "Name containing digits": name_contains_digits,
        "Name case differences": name_case_difference,
        "City surrounding whitespace": city_whitespace,
        "City multiple spaces": city_multiple_spaces,
        "City case differences": city_case_difference
    }

    summary = {}
    samples = {}

    print("\n" + "=" * 75)
    print("CUSTOMER TEXT AND FORMAT PROFILING")
    print("=" * 75)

    for check_name, condition in checks.items():

        count = int(condition.sum())

        summary[check_name] = count

        print(f"{check_name:<50} | {count:>10,}")

        if count > 0:

            samples[check_name] = (
                df.loc[condition].head(5)
            )

    summary["Distinct cities before"] = cities_before
    summary["Distinct cities after"] = cities_after

    print("-" * 75)

    print(f"Distinct cities before standardization: {cities_before}")
    print(f"Distinct cities after standardization: {cities_after}")

    print("\nORIGINAL CITY FREQUENCY DISTRIBUTION")
    print("-" * 75)

    for city_value, count in city_distribution.items():

        print(f"{repr(city_value):<30} | {count:>10,}")

    print("\nSAMPLE FORMATTING ISSUES")
    print("-" * 75)

    if samples:

        for issue, sample in samples.items():

            print(f"\n{issue}")
            print("-" * 75)

            print(
                sample.map(repr).to_string(index=False)
            )

    else:

        print("No formatting issues detected.")

    print("=" * 75)

    return {
        "summary": summary,
        "samples": samples,
        "city_distribution": city_distribution
    }

def profile_signup_dates(df):

    """Profile customer signup dates without modifying raw data."""

    signup_date = df["signup_date"]

    missing_placeholders = {
        "null", "none", "nan", "n/a", "na"
    }

    # Temporarily remove surrounding whitespace
    stripped_date = signup_date.str.strip()

    # 1. Missing signup dates
    is_missing = (
        signup_date.isna()
        | stripped_date.eq("")
        | stripped_date.str.lower().isin(
            missing_placeholders
        )
    )

    present = ~is_missing

    # 2. Surrounding whitespace
    date_whitespace = (
        present
        & signup_date.ne(stripped_date)
    )

    # 3. Expected date format
    correct_format = stripped_date.str.fullmatch(
        r"[0-9]{4}-[0-9]{2}-[0-9]{2}",
        na=False
    )

    invalid_format = present & ~correct_format

    # Temporarily convert correctly formatted dates
    converted_date = pd.to_datetime(
        stripped_date.where(present & correct_format),
        format="%Y-%m-%d",
        errors="coerce"
    )

    # 4. Invalid or unparseable calendar dates
    invalid_calendar_date = (
        present
        & correct_format
        & converted_date.isna()
    )

    # 5. Future signup dates
    today = pd.Timestamp.today().normalize()

    future_date = converted_date > today

    # Identify valid dates
    valid_dates = converted_date[
        converted_date.notna() & ~future_date
    ]

    # 6. Earliest valid signup date
    earliest_date = valid_dates.min()

    # 7. Latest valid signup date
    latest_date = valid_dates.max()

    # 8. Year-wise distribution
    yearly_distribution = (
        valid_dates.dt.year
        .value_counts()
        .sort_index()
    )

    # 9. Month-wise distribution
    monthly_distribution = (
        valid_dates.dt.to_period("M")
        .value_counts()
        .sort_index()
    )

    # Prepare profiling checks
    checks = {
        "Missing signup dates": is_missing,
        "Date surrounding whitespace": date_whitespace,
        "Invalid date format": invalid_format,
        "Invalid calendar dates": invalid_calendar_date,
        "Future signup dates": future_date
    }

    summary = {}
    samples = {}

    print("\n" + "=" * 75)
    print("CUSTOMER SIGNUP DATE PROFILING")
    print("=" * 75)

    for check_name, condition in checks.items():

        count = int(condition.sum())

        summary[check_name] = count

        print(f"{check_name:<45} | {count:>10,}")

        if count > 0:

            samples[check_name] = (
                df.loc[condition].head(5)
            )

    print("-" * 75)

    print(f"Total records: {len(df):,}")
    print(f"Valid signup dates: {len(valid_dates):,}")
    print(f"Earliest signup date: {earliest_date}")
    print(f"Latest signup date: {latest_date}")

    print("\nYEAR-WISE SIGNUP DISTRIBUTION")
    print("-" * 75)

    print(yearly_distribution.to_string())

    print("\nMONTH-WISE SIGNUP DISTRIBUTION")
    print("-" * 75)

    print(monthly_distribution.to_string())

    print("\nSAMPLE DATE ISSUES")
    print("-" * 75)

    if samples:

        for issue, sample in samples.items():

            print(f"\n{issue}")
            print(sample.map(repr).to_string(index=False))

    else:

        print("No date issues detected.")

    print("=" * 75)

    return {
        "summary": summary,
        "valid_dates": len(valid_dates),
        "earliest_date": earliest_date,
        "latest_date": latest_date,
        "yearly_distribution": yearly_distribution,
        "monthly_distribution": monthly_distribution,
        "samples": samples
    }

if __name__ == "__main__":

    missing_profile = profile_missing_values(df)
    duplicate_profile = profile_duplicates(df)
    text_profile = profile_text_formats(df)
    date_profile = profile_signup_dates(df)

