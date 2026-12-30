"""Export PostgreSQL warehouse tables to Parquet files."""

from contextlib import closing
from psycopg2.sql import Identifier

import pandas as pd
from psycopg2 import sql

from src.config.settings import (
    PARQUET_DATA_DIR,
    WAREHOUSE_SCHEMA
)

from src.database.connection import get_connection

from src.loading.common_loading import get_table_count

def fetch_table_data(cursor, table_name):
    """
    Fetch all records from a PostgreSQL table into a Pandas DataFrame.
    """
    
    schema_ident = Identifier(WAREHOUSE_SCHEMA)
    table_ident = Identifier(table_name)
    query = sql.SQL("SELECT * FROM {}.{}").format(schema_ident, table_ident)

    cursor.execute(query)
    records = cursor.fetchall()
    column_names = [description[0] for description in cursor.description]
    df = pd.DataFrame(records, columns=column_names)

    return df

def export_to_parquet(df, table_name):
    """
    Export a Pandas DataFrame to a Parquet file.

    Parameters
    ----------
    df : pandas.DataFrame
        The DataFrame to export.
    table_name : str
        The name of the table (used to generate the filename).

    Returns
    -------
    pathlib.Path
        The full path to the exported Parquet file.
    """
    # 1. Ensure the output directory exists
    PARQUET_DATA_DIR.mkdir(parents=True, exist_ok=True)

    # 2. Generate the output filename dynamically
    filename = f"{table_name}.parquet"
    file_path = PARQUET_DATA_DIR / filename

    # 3. Export the DataFrame using Pandas with PyArrow engine
    df.to_parquet(
        path=file_path,
        engine="pyarrow",
        compression="snappy",
        index=False
    )

    return file_path

# ------------------------------------------------------------------
# Part B — Main function
# ------------------------------------------------------------------
def main():
    # 1. List of all seven warehouse table names
    table_list = [
        "dim_date",
        "dim_customer",
        "dim_driver",
        "dim_ride_status",
        "dim_payment_details",
        "fact_rides",
        "fact_payments",
    ]

    # 2. Empty summary list
    export_summary = []

    # 3. Cumulative record counter
    total_records_exported = 0

    # 4-6. Single connection + cursor reused across all tables
    with closing(get_connection()) as conn:
        with conn.cursor() as cur:
            for table_name in table_list:
                # 7. Display current table
                print(f"Exporting: {table_name}")

                # 8. PostgreSQL record count
                pg_count = get_table_count(cur, table_name)

                # 9. Fetch DataFrame
                df = fetch_table_data(cur, table_name)

                # 10. DataFrame record count
                df_count = len(df)

                # 11-12. Compare and raise if mismatch
                if pg_count != df_count:
                    raise ValueError(
                        f"Record count mismatch for {table_name}: "
                        f"PostgreSQL={pg_count}, DataFrame={df_count}"
                    )

                # 13. Export to Parquet
                file_path = export_to_parquet(df, table_name)

                # 14. File size in bytes
                file_size_bytes = file_path.stat().st_size

                # 15. Convert to MiB and round to 4 decimals
                file_size_mib = round(file_size_bytes / (1024 * 1024), 4)

                # 16. Update cumulative counter
                total_records_exported += df_count

                # 17. Append summary row
                export_summary.append({
                    "table_name": table_name,
                    "postgresql_records": pg_count,
                    "exported_records": df_count,
                    "file_name": file_path.name,
                    "file_size_mib": file_size_mib,
                    "status": "SUCCESS",
                })

                # Release DataFrame to free memory
                del df

    # 18. Convert summary to DataFrame
    summary_df = pd.DataFrame(export_summary)

    # 19. Display complete export summary
    print("\n=== EXPORT SUMMARY ===\n")
    # Format for neat terminal output
    print(summary_df.to_string(index=False))

    # 20-21. Display totals
    print(f"\nTotal tables exported: {len(export_summary)}")
    print(f"Total records exported: {total_records_exported}")


# 22. Main execution block
if __name__ == "__main__":
    main()

