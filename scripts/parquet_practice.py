import pandas as pd

data = {
    "ride_id": [101, 102, 103, 104, 105, 106, 107, 108, 109, 110],
    "customer_id" : [1001,1002,1003,1004,1005,1006,1007,1008,1009,1010],
    "city" : ["Ahmedabad", "Surat", "Mumbai", "Ahmedabad", "Surat", "Mumbai", "Ahmedabad", "Delhi", "Delhi", "Mumbai"],
    "fare" : [250.50, 180.00, 350.75, 420.00, 150.25, 550.50, 320.00, 280.75, 190.50, 650.00],
    "distance_km": [12.5, 8.2, 18.4, 22.1, 6.8, 28.5, 15.2, 13.6, 9.4, 32.8],
    "ride_status": ["Completed", "Cancelled", "Completed", "Completed", "Cancelled", "Completed", "Pending", "Completed", "Cancelled", "Completed"],
    "ride_date": ["2026-12-01", "2026-12-02", "2026-12-03", "2026-12-04", "2026-12-05", "2026-12-06", "2026-12-07", "2026-12-08", "2026-12-09", "2026-12-10"]
}

# Create a DataFrame
df = pd.DataFrame(data)
print("\nDataFrame:")
print(df)

# column names
print("\nColumn names:", df.columns.tolist())

# 1. Total records
print("Total records:", len(df))

# 2. Total columns
print("Total columns:", len(df.columns))

# 3. DataFrame shape
print("DataFrame shape:", df.shape)

# 4. First ride ID
print("First ride ID:", df["ride_id"].iloc[0])

# 5. Last ride ID
print("Last ride ID:", df["ride_id"].iloc[-1])

print("\nData types before conversion:")
print(df.dtypes)

# convert ride_date dataType to datetime
df["ride_date"] = pd.to_datetime(
    df["ride_date"],
    format="%Y-%m-%d",
    errors="raise"
)

# After conversion
print(df.dtypes)

# Check for missing values in each column
print(df.isna().sum())

parquet_path = "data/parquet/sample_rides.parquet"

df.to_parquet(
    parquet_path,
    engine="pyarrow",
    compression="snappy",
    index=False
)

# --- After-conversion display statements ---
print("=== PARQUET EXPORT SUCCESSFUL ===")
print(f"File saved to: {parquet_path}")
print(f"Records exported: {len(df)}")

# — Read the Parquet file back into a DataFrame

parquet_df = pd.read_parquet(
    parquet_path,
    engine="pyarrow"
)

# --- Complete retrieved DataFrame ---
print("=== PARQUET READ SUCCESSFUL ===")
print("\nRetrieved DataFrame:" ,parquet_df)

# --- Shape ---
print("\nShape:", parquet_df.shape)

# --- Column names ---
print("\nColumn names:" ,parquet_df.columns.tolist())

# --- Data types ---
print("\nData types:" ,parquet_df.dtypes)

# --- Total record count ---
print("\nTotal records:", len(parquet_df))

# — Column pruning during Parquet read (projection pushdown)

selected_df = pd.read_parquet(
    parquet_path,
    engine="pyarrow",
    columns=["city", "fare", "ride_status"]
)

# --- Retrieved DataFrame ---
print("=== COLUMN PRUNED READ SUCCESSFUL ===")
print("\nSelected DataFrame:" ,selected_df)

# --- Shape ---
print("\nShape:", selected_df.shape)

# --- Column names ---
print("\nColumn names:" , selected_df.columns.tolist())

# --- Total record count ---
print("\nTotal records:", len(selected_df))

# — Parquet data integrity verification

print("=== PARQUET DATA INTEGRITY VERIFICATION ===\n")

# 1. Compare record counts
row_count_match = len(df) == len(parquet_df)

# 2. Compare column counts
column_count_match = df.shape[1] == parquet_df.shape[1]

# 3. Compare column names and their order
column_names_match = df.columns.tolist() == parquet_df.columns.tolist()

# 4. Compare data types column by column
data_types_match = df.dtypes.equals(parquet_df.dtypes)

# 5. Compare missing value counts per column
null_count_match = df.isna().sum().equals(parquet_df.isna().sum())

# 6. Compare complete DataFrames (values, shape, index, dtypes)
data_match = df.equals(parquet_df)

# --- Display individual results ---
print(f"Row count match: {row_count_match}")
print(f"Column count match: {column_count_match}")
print(f"Column names match: {column_names_match}")
print(f"Data types match: {data_types_match}")
print(f"Null count match: {null_count_match}")
print(f"Complete data match: {data_match}")

# --- Final verification using all() ---
all_passed = all([
    row_count_match,
    column_count_match,
    column_names_match,
    data_types_match,
    null_count_match,
    data_match
])

if all_passed:
    print("\nFinal verification: PASSED")
else:
    print("\nFinal verification: FAILED")