# ============================================================
# 1 — Inspect Parquet file using DuckDB SQL
# ============================================================

import duckdb

# Read all data directly from Parquet using DuckDB SQL
all_rides = duckdb.sql("""
    SELECT *
    FROM read_parquet('data/parquet/sample_rides.parquet')
""").df()

# --- Display complete dataset ---
print("=== COMPLETE RIDE-SHARING DATASET ===\n")
print(all_rides)

# --- Total record count ---
print("\nTotal records:", len(all_rides))

# --- DataFrame shape ---
print("Shape:", all_rides.shape)

# ============================================================
# 2 — Column pruning with DuckDB SQL
# ============================================================

# Read only the four required columns directly from Parquet using DuckDB SQL
selected_rides = duckdb.sql("""
    SELECT ride_id, city, fare, distance_km
    FROM read_parquet('data/parquet/sample_rides.parquet')
""").df()

# --- Retrieve DataFrame ---
print("=== SELECTED COLUMNS (COLUMN PRUNING) ===\n")
print(selected_rides)

# --- Shape ---
print("\nShape:", selected_rides.shape)

# --- Column names ---
print("Column names:", selected_rides.columns.tolist())

# --- Total record count ---
print("Total records:", len(selected_rides))

# ============================================================
# 3 — Filter completed rides using DuckDB SQL
# ============================================================

# Read only the five required columns and filter for Completed rides
completed_rides = duckdb.sql("""
    SELECT ride_id, city, fare, ride_status, ride_date
    FROM read_parquet('data/parquet/sample_rides.parquet')
    WHERE ride_status = 'Completed'
""").df()

# --- Retrieved DataFrame ---
print("=== COMPLETED RIDES ===\n")
print(completed_rides)

# --- Shape ---
print("\nShape:", completed_rides.shape)

# --- Column names ---
print("Column names:", completed_rides.columns.tolist())

# --- Total record count ---
print("Total records:", len(completed_rides))

# ============================================================
# 4 — High-value, long-distance completed rides
# ============================================================

high_value_rides = duckdb.sql("""
    SELECT ride_id, city, fare, distance_km, ride_status
    FROM read_parquet('data/parquet/sample_rides.parquet')
    WHERE ride_status = 'Completed'
      AND fare >= 350
      AND distance_km > 15
    ORDER BY fare DESC
""").df()

# --- Retrieved DataFrame ---
print("=== HIGH-VALUE, LONG-DISTANCE COMPLETED RIDES ===\n")
print(high_value_rides)

# --- Shape ---
print("\nShape:", high_value_rides.shape)

# --- Column names ---
print("Column names:", high_value_rides.columns.tolist())

# --- Total record count ---
print("Total records:", len(high_value_rides))

# ============================================================
# 5 — Revenue summary for completed rides
# ============================================================

revenue_summary = duckdb.sql("""
    SELECT
        COUNT(*) AS total_completed_rides,
        ROUND(SUM(fare), 2) AS total_revenue,
        ROUND(AVG(fare), 2) AS average_fare,
        MIN(fare) AS minimum_fare,
        MAX(fare) AS maximum_fare
    FROM read_parquet('data/parquet/sample_rides.parquet')
    WHERE ride_status = 'Completed'
""").df()

# --- Display result ---
print("=== REVENUE SUMMARY (COMPLETED RIDES) ===\n")
print(revenue_summary)

# --- Shape ---
print("\nShape:", revenue_summary.shape)

# ============================================================
# 6 — City-level revenue summary
# ============================================================

city_revenue_summary = duckdb.sql("""
    SELECT
        city,
        COUNT(*) AS total_completed_rides,
        ROUND(SUM(fare), 2) AS total_revenue,
        ROUND(AVG(fare), 2) AS average_fare,
        MIN(fare) AS minimum_fare,
        MAX(fare) AS maximum_fare
    FROM read_parquet('data/parquet/sample_rides.parquet')
    WHERE ride_status = 'Completed'
    GROUP BY city
    ORDER BY total_revenue DESC
""").df()

# --- Display result ---
print("=== CITY-LEVEL REVENUE SUMMARY ===\n")
print(city_revenue_summary)

# --- Shape ---
print("\nShape:", city_revenue_summary.shape)

# --- Total number of cities ---
print("Total cities:", len(city_revenue_summary))

# ============================================================
# 7 — Ride status distribution analysis
# ============================================================

ride_status_summary = duckdb.sql("""
    SELECT
        ride_status,
        COUNT(*) AS total_rides,
        ROUND(100.0 * COUNT(*) / SUM(COUNT(*)) OVER(), 2) AS ride_percentage,
        ROUND(SUM(fare), 2) AS total_fare,
        ROUND(AVG(fare), 2) AS average_fare
    FROM read_parquet('data/parquet/sample_rides.parquet')
    GROUP BY ride_status
    ORDER BY total_rides DESC
""").df()

# --- Display result ---
print("=== RIDE STATUS DISTRIBUTION ===\n")
print(ride_status_summary)

# --- Shape ---
print("\nShape:", ride_status_summary.shape)

# --- Total number of statuses ---
print("Total statuses:", len(ride_status_summary))

# ============================================================
# 8 — Top two revenue-generating cities
# ============================================================

top_revenue_cities = duckdb.sql("""
    SELECT
        city,
        COUNT(*) AS total_completed_rides,
        ROUND(SUM(fare), 2) AS total_revenue,
        ROUND(AVG(fare), 2) AS average_fare,
        ROUND(100.0 * SUM(fare) / SUM(SUM(fare)) OVER(), 2) AS revenue_percentage
    FROM read_parquet('data/parquet/sample_rides.parquet')
    WHERE ride_status = 'Completed'
    GROUP BY city
    ORDER BY total_revenue DESC
    LIMIT 2
""").df()

# --- Display result ---
print("=== TOP TWO REVENUE-GENERATING CITIES ===\n")
print(top_revenue_cities)

# --- Shape ---
print("\nShape:", top_revenue_cities.shape)

# --- Total number of cities returned ---
print("Total cities returned:", len(top_revenue_cities))

# ============================================================
# 9 — City-wise performance for high-value rides (Dec 3–10)
# ============================================================

filtered_city_summary = duckdb.sql("""
    SELECT
        city,
        COUNT(*) AS total_rides,
        ROUND(SUM(fare), 2) AS total_revenue,
        ROUND(AVG(fare), 2) AS average_fare,
        ROUND(SUM(distance_km), 2) AS total_distance,
        ROUND(AVG(distance_km), 2) AS average_distance
    FROM read_parquet('data/parquet/sample_rides.parquet')
    WHERE ride_status = 'Completed'
      AND fare >= 300
      AND ride_date >= '2026-12-03'
      AND ride_date < '2026-12-10'
    GROUP BY city
    ORDER BY total_revenue DESC
""").df()

# --- Display result ---
print("=== CITY-WISE PERFORMANCE (HIGH-VALUE COMPLETED RIDES) ===\n")
print(filtered_city_summary)

# --- Shape ---
print("\nShape:", filtered_city_summary.shape)

# --- Total number of cities ---
print("Total cities:", len(filtered_city_summary))

# ============================================================
# 10 — Comprehensive city-wise performance report
# ============================================================

city_performance_report = duckdb.sql("""
    SELECT
        city,
        COUNT(*) AS total_rides,
        COUNT(CASE WHEN ride_status = 'Completed' THEN 1 END) AS completed_rides,
        COUNT(CASE WHEN ride_status = 'Cancelled' THEN 1 END) AS cancelled_rides,
        COUNT(CASE WHEN ride_status = 'Pending' THEN 1 END) AS pending_rides,
        ROUND(100.0 * COUNT(CASE WHEN ride_status = 'Completed' THEN 1 END) / COUNT(*), 2) AS completion_rate,
        ROUND(100.0 * COUNT(CASE WHEN ride_status = 'Cancelled' THEN 1 END) / COUNT(*), 2) AS cancellation_rate,
        ROUND(SUM(CASE WHEN ride_status = 'Completed' THEN fare ELSE 0 END), 2) AS total_revenue,
        ROUND(COALESCE(AVG(CASE WHEN ride_status = 'Completed' THEN fare END), 0), 2) AS average_completed_fare
    FROM read_parquet('data/parquet/sample_rides.parquet')
    GROUP BY city
    ORDER BY total_revenue DESC
""").df()

# --- Display result ---
print("=== COMPREHENSIVE CITY-WISE PERFORMANCE REPORT ===\n")
print(city_performance_report.to_string(index=False))

# --- Shape ---
print("\nShape:", city_performance_report.shape)

# --- Total number of cities ---
print("Total cities:", len(city_performance_report))