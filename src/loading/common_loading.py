"""Reusable PostgreSQL batch loading utilities."""

import numpy as np
import pandas as pd

from psycopg2 import sql
from psycopg2.extras import execute_values

from src.config.settings import (
    DB_BATCH_SIZE,
    WAREHOUSE_SCHEMA
)

from src.utils.logger import get_logger


logger = get_logger(__name__)


# ============================================================
# 1. CONVERT PANDAS VALUES TO PYTHON VALUES
# ============================================================

def convert_to_python(value):
    """Convert individual Pandas and NumPy values for PostgreSQL."""

    if pd.isna(value):

        return None

    if isinstance(value, pd.Timestamp):

        return value.to_pydatetime()

    if isinstance(value, np.generic):

        return value.item()

    return value


# ============================================================
# 2. VALIDATE LOADING COLUMNS
# ============================================================

def validate_loading_columns(df, columns):
    """Validate required DataFrame columns before loading."""

    if not columns:

        raise ValueError("Loading columns cannot be empty")

    # check for duplicate loading columns
    if len(columns) != len(set(columns)):

        raise ValueError("Duplicate loading columns are not allowed")

    # check for duplicate dataframe columns
    if not df.columns.is_unique:

        raise ValueError("DataFrame column names must be unique")

    missing_columns = []

    for column in columns:

        if column not in df.columns:

            missing_columns.append(column)

    if missing_columns:

        raise ValueError(f"Missing loading columns: {missing_columns}")


# ============================================================
# 3. PREPARE RECORD BATCHES
# ============================================================

def prepare_record_batches(
    df,
    columns,
    batch_size=DB_BATCH_SIZE
):
    """Yield PostgreSQL-compatible records in manageable batches."""

    if type(batch_size) is not int or batch_size <= 0:

        raise ValueError(
            "Batch size must be a positive integer"
        )

    validate_loading_columns(df, columns)

    total_records = len(df)

    for start in range(0, total_records, batch_size):

        end = start + batch_size

        batch_df = df.iloc[start:end][columns]

        records = [

            tuple(convert_to_python(value) for value in row)

            for row in batch_df.itertuples(
                index=False,
                name=None
            )
        ]

        yield records


# ============================================================
# 4. GET TABLE RECORD COUNT
# ============================================================

def get_table_count(
    cursor,
    table_name,
    schema_name=WAREHOUSE_SCHEMA
):
    """Return the number of records in a PostgreSQL table."""

    query = sql.SQL(
        "SELECT COUNT(*) FROM {}.{}"
    ).format(
        sql.Identifier(schema_name),
        sql.Identifier(table_name)
    )

    cursor.execute(query)

    return cursor.fetchone()[0]


# ============================================================
# 5. EXECUTE BATCH INSERTS OR UPSERTS
# ============================================================

def execute_batch_load(
    cursor,
    df,
    columns,
    insert_query,
    table_name,
    batch_size=DB_BATCH_SIZE
):
    """Execute a bulk insert or upsert using an existing cursor."""

    total_records = len(df)

    processed_records = 0

    affected_records = 0

    total_batches = 0

    for batch in prepare_record_batches(df,columns,batch_size):

        total_batches += 1

        execute_values(
            cursor,
            insert_query,
            batch,
            page_size=len(batch)
        )

        batch_affected = cursor.rowcount

        if not 0 <= batch_affected <= len(batch):

            raise ValueError("Unexpected affected record count")

        affected_records += batch_affected

        processed_records += len(batch)

        logger.info(
            "%s batch %s completed | "
            "Processed: %s | Affected: %s | "
            "Cumulative: %s",
            table_name,
            total_batches,
            len(batch),
            batch_affected,
            processed_records
        )

    skipped_records = (
        processed_records - affected_records
    )

    if processed_records != total_records:

        raise ValueError(
            "Batch processing record count mismatch"
        )

    return {
        "source_records": total_records,
        "processed_records": processed_records,
        "affected_records": affected_records,
        "skipped_records": skipped_records,
        "total_batches": total_batches
    }