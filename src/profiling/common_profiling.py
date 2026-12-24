"""Reusable data profiling functions for the ride-sharing pipeline."""

import pandas as pd


# ============================================================
# COMMON CONFIGURATION
# ============================================================

PLACEHOLDERS = {
    "null",
    "none",
    "nan",
    "n/a",
    "na"
}


# ============================================================
# HELPER 1 - IDENTIFY MISSING VALUE TYPES
# ============================================================

def missing_masks(series):

    """Identify different representations of missing values."""

    text = series.astype("string")

    stripped = text.str.strip()

    return pd.DataFrame({

        "null": series.isna(),

        "empty": text.eq("").fillna(False),

        "whitespace": text.str.fullmatch(
            r"\s+",
            na=False
        ),

        "placeholder": stripped.str.lower().isin(
            PLACEHOLDERS
        )

    }).astype(bool)


# ============================================================
# HELPER 2 - RETRIEVE NON-MISSING VALUES
# ============================================================

def present_values(series):

    """Return values that are not classified as missing."""

    missing = missing_masks(series).any(axis=1)

    return series[~missing]


# ============================================================
# 1. DATASET STRUCTURE PROFILING
# ============================================================

def profile_structure(df):

    """Profile dataset structure and memory consumption."""

    return {

        "rows": len(df),

        "columns": len(df.columns),

        "memory_mib": round(
            df.memory_usage(deep=True).sum() / 1024**2,
            4
        ),

        "types": df.dtypes.astype(str).to_dict()

    }


# ============================================================
# 2. MISSING VALUE PROFILING
# ============================================================

def profile_missing_values(df):

    """Profile missing values across all columns."""

    results = []

    affected = pd.Series(False, index=df.index)

    for column in df.columns:

        masks = missing_masks(df[column])

        missing = masks.any(axis=1)

        affected = affected | missing

        count = int(missing.sum())

        results.append({

            "column": column,

            **masks.sum().to_dict(),

            "total_missing": count,

            "missing_pct": (
                round(count * 100 / len(df), 2)
                if len(df)
                else 0.0
            )

        })

    return {

        "summary": pd.DataFrame(results),

        "rows_with_missing": int(affected.sum()),

        "rows_without_missing": int((~affected).sum())

    }


# ============================================================
# 3. DUPLICATE PROFILING
# ============================================================

def profile_duplicates(df, id_column):

    """Identify exact duplicates and conflicting identifiers."""

    ids = present_values(df[id_column])

    repeated = ids[
        ids.duplicated(keep=False)
    ]

    group_rows = df[
        df[id_column].isin(repeated)
    ]

    other = [
        column for column in df.columns
        if column != id_column
    ]

    conflicts = pd.Index([])

    if other and not group_rows.empty:

        counts = (
            group_rows
            .groupby(id_column)[other]
            .nunique(dropna=False)
        )

        conflicts = counts.index[
            counts.gt(1).any(axis=1)
        ]

    extra = int(df.duplicated().sum())

    repeated_count = int(repeated.nunique())

    return {

        "total_rows": len(df),

        "missing_id_rows": len(df) - len(ids),

        "unique_ids": int(ids.nunique()),

        "extra_exact_duplicates": extra,

        "exact_duplicate_group_rows": int(
            df.duplicated(keep=False).sum()
        ),

        "extra_id_occurrences": int(
            ids.duplicated().sum()
        ),

        "repeated_id_rows": len(repeated),

        "distinct_repeated_ids": repeated_count,

        "conflicting_ids": len(conflicts),

        "identical_repeated_ids": (
            repeated_count - len(conflicts)
        ),

        "exact_duplicate_pct": (
            round(extra * 100 / len(df), 2)
            if len(df)
            else 0.0
        ),

        "sample_conflicting_ids": conflicts[:5].tolist()

    }


# ============================================================
# 4. IDENTIFIER FORMAT PROFILING
# ============================================================

def profile_identifier(df, column, pattern, length=None):

    """Profile identifier format, length and whitespace."""

    text = present_values(
        df[column]
    ).astype("string")

    invalid = ~text.str.fullmatch(pattern)

    result = {

        "invalid_format": int(invalid.sum()),

        "surrounding_spaces": int(
            text.ne(text.str.strip()).sum()
        ),

        "examples": text[invalid].head(5).tolist()

    }

    if length is not None:

        result["invalid_length"] = int(
            text.str.len().ne(length).sum()
        )

    return result


# ============================================================
# 5. TEXT FORMAT PROFILING
# ============================================================

def profile_text_column(df, column):

    """Identify potential text formatting inconsistencies."""

    text = present_values(
        df[column]
    ).astype("string")

    return {

        "surrounding_spaces": int(
            text.ne(text.str.strip()).sum()
        ),

        "repeated_whitespace": int(
            text.str.contains(r"\s{2,}").sum()
        ),

        "contains_digits": int(
            text.str.contains(r"[0-9]").sum()
        ),

        "title_case_differences": int(
            text.ne(text.str.title()).sum()
        )

    }


# ============================================================
# 6. CATEGORICAL DATA PROFILING
# ============================================================

def profile_categories(df, column):

    """Compare original and standardized category values."""

    text = present_values(
        df[column]
    ).astype("string")

    normalized = (
        text.str.strip()
        .str.replace(r"\s+", " ", regex=True)
        .str.lower()
    )

    return {

        "distinct_before": text.nunique(),

        "distinct_after": normalized.nunique(),

        "frequencies": text.value_counts()

    }


# ============================================================
# 7. DATE AND TIMESTAMP PROFILING
# ============================================================

def profile_date_column(
    df,
    column,
    date_format="%Y-%m-%d",
    as_of=None
):

    """Profile date conversion failures and future dates."""

    text = present_values(
        df[column]
    ).astype("string")

    stripped = text.str.strip()

    parsed = pd.to_datetime(
        stripped,
        format=date_format,
        errors="coerce"
    )

    cutoff = (
        pd.Timestamp.today()
        if as_of is None
        else pd.Timestamp(as_of)
    )

    future = (
        parsed.dt.normalize() > cutoff.normalize()
    )

    valid = parsed[
        parsed.notna() & ~future
    ]

    return {

        "surrounding_spaces": int(
            text.ne(stripped).sum()
        ),

        "unparseable": int(
            parsed.isna().sum()
        ),

        "future_dates": int(
            future.sum()
        ),

        "valid_dates": len(valid),

        "earliest": valid.min(),

        "latest": valid.max(),

        "examples_unparseable": (
            text[parsed.isna()].head(5).tolist()
        )

    }


# ============================================================
# 8. NUMERIC DATA PROFILING
# ============================================================

def profile_numeric_column(df, column):

    """Profile numeric conversion and value ranges."""

    values = present_values(df[column])

    numbers = pd.to_numeric(
        values,
        errors="coerce"
    )

    infinite = numbers.isin([
        float("inf"),
        float("-inf")
    ])

    finite = numbers[
        numbers.notna() & ~infinite
    ]

    return {

        "conversion_failures": int(
            numbers.isna().sum()
        ),

        "infinite_values": int(
            infinite.sum()
        ),

        "negative": int(
            finite.lt(0).sum()
        ),

        "zero": int(
            finite.eq(0).sum()
        ),

        "positive": int(
            finite.gt(0).sum()
        ),

        "minimum": finite.min(),

        "maximum": finite.max(),

        "examples_invalid": (
            values[numbers.isna()].head(5).tolist()
        )

    }