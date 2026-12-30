"""Verify exported warehouse Parquet files against PostgreSQL."""

from contextlib import closing

import duckdb
import pandas as pd

from src.config.settings import PARQUET_DATA_DIR
from src.database.connection import get_connection
from src.loading.common_loading import get_table_count


# ============================================================
# 1. GET PARQUET RECORD COUNT USING DUCKDB
# ============================================================

def get_parquet_count(file_path):
    """Count records in a Parquet file using DuckDB SQL."""

    query = "SELECT COUNT(*) FROM read_parquet(?)"

    result = duckdb.execute(
        query,
        [str(file_path)]
    ).fetchone()

    return int(result[0])


# ============================================================
# 2. VERIFY PARQUET FILE AND RECONCILE RECORD COUNTS
# ============================================================

def verify_parquet_file(cursor, table_name):
    """Verify a Parquet file against its PostgreSQL source table."""

    # Generate the Parquet file path dynamically
    file_path = PARQUET_DATA_DIR / f"{table_name}.parquet"

    # Check whether the file exists
    file_exists = file_path.is_file()

    # Retrieve file size in bytes
    if file_exists:
        file_size_bytes = file_path.stat().st_size
    else:
        file_size_bytes = 0

    # Convert bytes into MiB
    file_size_mib = round(
        file_size_bytes / (1024 * 1024), 4
    )

    # Retrieve PostgreSQL record count
    pg_records = get_table_count(cursor, table_name)

    # Initialize verification results
    parquet_records = None
    difference = None
    status = "FAIL"

    # Verify file validity before querying DuckDB
    if file_exists and file_size_bytes > 0:

        try:
            # Retrieve actual Parquet record count
            parquet_records = get_parquet_count(file_path)

            # Calculate record count difference
            difference = parquet_records - pg_records

            # Determine reconciliation status
            if difference == 0:
                status = "PASS"

        except duckdb.Error as error:
            print(f"Error reading {file_path.name}: {error}")

    # Return verification results
    return {
        "table_name": table_name,
        "file_name": file_path.name,
        "file_exists": file_exists,
        "file_size_bytes": file_size_bytes,
        "file_size_mib": file_size_mib,
        "postgresql_records": pg_records,
        "parquet_records": parquet_records,
        "difference": difference,
        "status": status,
    }


# ============================================================
# 3. MAIN VERIFICATION FUNCTION
# ============================================================

def main():
    """Verify all seven warehouse Parquet files."""

    # Warehouse tables to verify
    table_list = [
        "dim_date",
        "dim_customer",
        "dim_driver",
        "dim_ride_status",
        "dim_payment_details",
        "fact_rides",
        "fact_payments",
    ]

    # Store individual verification results
    verification_results = []

    print("=== POSTGRESQL VS PARQUET RECONCILIATION ===\n")

    # Open a single PostgreSQL connection
    with closing(get_connection()) as conn:

        # Create a cursor
        with conn.cursor() as cur:

            # Verify each warehouse table
            for table_name in table_list:

                print(f"Verifying: {table_name}")

                result = verify_parquet_file(
                    cur,
                    table_name
                )

                verification_results.append(result)

    # ========================================================
    # 4. CREATE VERIFICATION SUMMARY
    # ========================================================

    verification_df = pd.DataFrame(verification_results)

    display_cols = [
        "table_name",
        "file_exists",
        "file_size_mib",
        "postgresql_records",
        "parquet_records",
        "difference",
        "status"
    ]

    print("\n=== VERIFICATION SUMMARY ===\n")

    print(
        verification_df[display_cols].to_string(index=False)
    )

    # ========================================================
    # 5. CALCULATE VERIFICATION TOTALS
    # ========================================================

    # Total tables checked
    total_tables = len(verification_results)

    # Total tables passed
    total_passed = sum(
        1 for result in verification_results
        if result["status"] == "PASS"
    )

    # Total tables failed
    total_failed = total_tables - total_passed

    # Total PostgreSQL records
    total_pg_records = sum(
        result["postgresql_records"]
        for result in verification_results
    )

    # Total successfully counted Parquet records
    total_pq_records = sum(
        result["parquet_records"]
        for result in verification_results
        if result["parquet_records"] is not None
    )

    # Calculate overall difference only when all counts exist
    if all(
        result["parquet_records"] is not None
        for result in verification_results
    ):
        overall_difference = total_pq_records - total_pg_records
    else:
        overall_difference = None

    # ========================================================
    # 6. DISPLAY FINAL RECONCILIATION RESULTS
    # ========================================================

    print("\n=== FINAL RECONCILIATION RESULTS ===\n")

    print(f"Total tables checked: {total_tables}")
    print(f"Total tables passed: {total_passed}")
    print(f"Total tables failed: {total_failed}")

    print(f"\nTotal PostgreSQL records: {total_pg_records}")
    print(f"Total Parquet records: {total_pq_records}")
    print(f"Total difference: {overall_difference}")

    # Final verification status
    if total_failed == 0 and overall_difference == 0:

        print("\nFINAL RECONCILIATION STATUS: PASSED")

    else:

        print("\nFINAL RECONCILIATION STATUS: FAILED")


# ============================================================
# 7. MAIN EXECUTION GUARD
# ============================================================

if __name__ == "__main__":
    main()