"""Reusable transformation functions for the ride-sharing pipeline."""

from decimal import Decimal, InvalidOperation, ROUND_HALF_UP

import pandas as pd


# Common missing value representations

MISSING_PLACEHOLDERS = {
    "",
    "null",
    "none",
    "nan",
    "n/a",
    "na",
}


# 1. Remove exact duplicate records

def remove_exact_duplicates(df):
    """Remove identical rows and return the duplicate count."""

    duplicate_mask = df.duplicated(keep="first")

    duplicate_count = int(duplicate_mask.sum())

    cleaned_df = (
        df.loc[~duplicate_mask]
        .copy()
        .reset_index(drop=True)
    )

    return cleaned_df, duplicate_count


# 2. Standardize missing values

def standardize_missing_values(series):
    """Convert nulls, blanks and placeholders into pd.NA."""

    text = series.astype("string")

    normalized = text.str.strip().str.lower()

    missing_mask = (text.isna() | normalized.isin(MISSING_PLACEHOLDERS))

    return text.mask(missing_mask, pd.NA)


# 3. Clean text

def clean_text(series):
    """Remove surrounding and repeated whitespace."""

    cleaned = standardize_missing_values(series)

    cleaned = (cleaned.str.strip().str.replace(r"\s+", " ", regex=True))

    return cleaned


# 4. Standardize city names

def standardize_city(series, fill_value="Unknown"):
    """Standardize city names and handle missing cities."""

    cleaned = clean_text(series)

    cleaned = cleaned.str.title()

    if fill_value is not None:
        cleaned = cleaned.fillna(fill_value)

    return cleaned


# 5. Standardize categorical values

def standardize_category(series, mapping, fill_value=None):
    """Standardize categories using a mapping dictionary."""

    cleaned = clean_text(series)

    normalized = cleaned.str.lower()

    standardized = normalized.replace(mapping)

    if fill_value is not None:
        standardized = standardized.fillna(fill_value)

    return standardized


# 6. Convert date and timestamp values

def convert_datetime(series, date_format):
    """Convert text into datetime values."""

    cleaned = clean_text(series)

    converted = pd.to_datetime(
        cleaned,
        format=date_format,
        errors="coerce"
    )

    return converted


# 7. Convert numeric values

def convert_numeric(series):
    """Convert values into numbers and remove infinity."""

    cleaned = standardize_missing_values(series)

    converted = pd.to_numeric(cleaned,errors="coerce")

    converted = converted.mask(converted.isin([float("inf"), float("-inf")]),pd.NA)

    return converted


# 8. Convert monetary values

def convert_currency(series):
    """Convert monetary values into two-decimal Decimal values."""

    cleaned = standardize_missing_values(series)

    def convert_value(value):

        if pd.isna(value):
            return pd.NA

        try:

            amount = Decimal(str(value).strip())

            if not amount.is_finite():
                return pd.NA

            return amount.quantize(
                Decimal("0.01"),
                rounding=ROUND_HALF_UP
            )

        except (InvalidOperation, ValueError):
            return pd.NA

    return cleaned.map(convert_value)


# 9. Create derived date columns

def add_date_features(
    df,
    date_column,
    prefix,
    include_hour=False,
    include_date=False
):
    """Create reusable date-related derived columns."""

    result = df.copy()

    dates = result[date_column]

    if not pd.api.types.is_datetime64_any_dtype(dates):

        raise TypeError(
            f"{date_column} must be a datetime column"
        )

    if include_date:

        result[f"{prefix}_date"] = dates.dt.normalize()

    result[f"{prefix}_year"] = (
        dates.dt.year.astype("Int16")
    )

    result[f"{prefix}_month"] = (
        dates.dt.month.astype("Int8")
    )

    if include_hour:

        result[f"{prefix}_hour"] = (
            dates.dt.hour.astype("Int8")
        )

    return result


# 10. Validate identifier formats

def validate_identifier(series, pattern):
    """Return True for identifiers matching the expected format."""

    text = series.astype("string")

    valid = (
        text.str.fullmatch(pattern)
        .fillna(False)
        .astype(bool)
    )

    return valid


# 11. Add data quality issues

def add_issue(issues, condition, reason):
    """Append an issue to records satisfying a condition."""

    if not issues.index.equals(condition.index):

        raise ValueError(
            "Issue and condition indexes must match"
        )

    result = issues.astype("string").fillna("").copy()

    condition = condition.fillna(False).astype(bool)

    existing_issue = result.ne("")

    first_issue = condition & ~existing_issue

    additional_issue = condition & existing_issue

    result.loc[first_issue] = reason
    
    result.loc[additional_issue] = (
        result.loc[additional_issue]
        + " | "
        + reason
    )

    return result


# 12. Separate accepted and quarantined records

def split_records(df, rejection_reasons, warning_reasons):
    """Separate records using rejection and warning reasons."""

    if not df.index.equals(rejection_reasons.index):

        raise ValueError(
            "Rejection reason index does not match DataFrame"
        )

    if not df.index.equals(warning_reasons.index):

        raise ValueError(
            "Warning reason index does not match DataFrame"
        )

    result = df.copy()

    result["rejection_reason"] = (
        rejection_reasons
        .astype("string")
        .fillna("")
    )

    result["warning_reason"] = (
        warning_reasons
        .astype("string")
        .fillna("")
    )

    result["has_warning"] = (
        result["warning_reason"].ne("")
    )

    rejection_mask = result["rejection_reason"].ne("")

    accepted = (
        result.loc[~rejection_mask]
        .copy()
        .reset_index(drop=True)
    )

    quarantined = (
        result.loc[rejection_mask]
        .copy()
        .reset_index(drop=True)
    )

    if len(accepted) + len(quarantined) != len(df):

        raise ValueError(
            "Record accounting verification failed"
        )

    return accepted, quarantined