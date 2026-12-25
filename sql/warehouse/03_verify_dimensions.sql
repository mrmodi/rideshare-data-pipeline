-- ============================================================
-- 1. DIMENSION RECORD COUNT VERIFICATION
-- ============================================================

WITH dimension_counts AS (

    SELECT
        'dim_date' AS table_name,
        1096 AS expected_records,
        COUNT(*) AS actual_records
    FROM warehouse.dim_date

    UNION ALL

    SELECT
        'dim_customer',
        49000,
        COUNT(*)
    FROM warehouse.dim_customer

    UNION ALL

    SELECT
        'dim_driver',
        10000,
        COUNT(*)
    FROM warehouse.dim_driver

    UNION ALL

    SELECT
        'dim_ride_status',
        2,
        COUNT(*)
    FROM warehouse.dim_ride_status

    UNION ALL

    SELECT
        'dim_payment_details',
        8,
        COUNT(*)
    FROM warehouse.dim_payment_details
)

SELECT
    table_name,
    expected_records,
    actual_records,
    actual_records - expected_records AS difference,

    CASE
        WHEN actual_records = expected_records
        THEN 'PASS'
        ELSE 'FAIL'
    END AS verification_status

FROM dimension_counts

ORDER BY table_name;

-- ============================================================
-- 2. BUSINESS KEY UNIQUENESS
-- ============================================================

SELECT
    'dim_customer' AS table_name,
    COUNT(*) - COUNT(DISTINCT customer_id)
        AS duplicate_records
FROM warehouse.dim_customer

UNION ALL

SELECT
    'dim_driver',
    COUNT(*) - COUNT(DISTINCT driver_id)
FROM warehouse.dim_driver

UNION ALL

SELECT
    'dim_date',
    COUNT(*) - COUNT(DISTINCT full_date)
FROM warehouse.dim_date

UNION ALL

SELECT
    'dim_ride_status',
    COUNT(*) - COUNT(DISTINCT ride_status)
FROM warehouse.dim_ride_status

UNION ALL

SELECT
    'dim_payment_details',
    COUNT(*) - COUNT(
        DISTINCT (payment_method, payment_status)
    )
FROM warehouse.dim_payment_details;

-- ============================================================
-- 3. CUSTOMER DATA QUALITY
-- ============================================================

SELECT
    COUNT(*) FILTER (
        WHERE customer_id !~ '^C[0-9]{6}$'
    ) AS invalid_customer_ids,

    COUNT(*) FILTER (
        WHERE BTRIM(name) = ''
    ) AS empty_names,

    COUNT(*) FILTER (
        WHERE BTRIM(city) = ''
    ) AS empty_cities,

    COUNT(*) FILTER (
        WHERE city <> BTRIM(city)
    ) AS city_whitespace,

    COUNT(*) FILTER (
        WHERE signup_year <> EXTRACT(YEAR FROM signup_date)
           OR signup_month <> EXTRACT(MONTH FROM signup_date)
    ) AS invalid_date_features,

    COUNT(*) FILTER (
        WHERE city = 'Unknown'
    ) AS unknown_cities

FROM warehouse.dim_customer;

-- ============================================================
-- 4. DRIVER DATA QUALITY
-- ============================================================

SELECT
    COUNT(*) FILTER (
        WHERE driver_id !~ '^D[0-9]{5}$'
    ) AS invalid_driver_ids,

    COUNT(*) FILTER (
        WHERE BTRIM(name) = ''
    ) AS empty_names,

    COUNT(*) FILTER (
        WHERE BTRIM(city) = ''
    ) AS empty_cities,

    COUNT(*) FILTER (
        WHERE vehicle_type NOT IN (
            'SUV',
            'Sedan',
            'Bike',
            'Auto',
            'Hatchback',
            'Unknown'
        )
    ) AS invalid_vehicle_types,

    COUNT(*) FILTER (
        WHERE join_year <> EXTRACT(YEAR FROM join_date)
           OR join_month <> EXTRACT(MONTH FROM join_date)
    ) AS invalid_date_features,

    COUNT(*) FILTER (
        WHERE city = 'Unknown'
    ) AS unknown_cities,

    COUNT(*) FILTER (
        WHERE vehicle_type = 'Unknown'
    ) AS unknown_vehicles

FROM warehouse.dim_driver;

-- ============================================================
-- 5. DATE DIMENSION COVERAGE
-- ============================================================

SELECT
    MIN(full_date) AS earliest_date,

    MAX(full_date) AS latest_date,

    COUNT(*) AS total_dates,

    MAX(full_date) - MIN(full_date) + 1
        AS expected_calendar_days,

    (MAX(full_date) - MIN(full_date) + 1)
        - COUNT(*) AS missing_calendar_days,

    COUNT(*) FILTER (
        WHERE is_weekend <>
            (EXTRACT(ISODOW FROM full_date) IN (6, 7))
    ) AS incorrect_weekend_flags

FROM warehouse.dim_date;

-- ============================================================
-- 6. TOTAL DIMENSION RECORDS
-- ============================================================

WITH dimension_summary AS (

    SELECT COUNT(*) AS records
    FROM warehouse.dim_customer

    UNION ALL

    SELECT COUNT(*)
    FROM warehouse.dim_driver

    UNION ALL

    SELECT COUNT(*)
    FROM warehouse.dim_date

    UNION ALL

    SELECT COUNT(*)
    FROM warehouse.dim_ride_status

    UNION ALL

    SELECT COUNT(*)
    FROM warehouse.dim_payment_details
)

SELECT
    COUNT(*) AS dimension_tables,

    SUM(records) AS total_dimension_records,

    60106 AS expected_dimension_records,

    SUM(records) - 60106 AS difference,

    CASE
        WHEN SUM(records) = 60106
        THEN 'PASS'
        ELSE 'FAIL'
    END AS verification_status

FROM dimension_summary;

-- ============================================================
-- 7. FACT TABLE BASELINE
-- ============================================================

SELECT
    'fact_rides' AS table_name,
    COUNT(*) AS total_records
FROM warehouse.fact_rides

UNION ALL

SELECT
    'fact_payments',
    COUNT(*)
FROM warehouse.fact_payments;