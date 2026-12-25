BEGIN;

-- ============================================================
-- 1. DATE DIMENSION
-- ============================================================

CREATE TABLE warehouse.dim_date (

    date_key INTEGER NOT NULL,

    full_date DATE NOT NULL,

    year SMALLINT NOT NULL,

    quarter SMALLINT NOT NULL,

    month SMALLINT NOT NULL,

    month_name TEXT NOT NULL,

    day SMALLINT NOT NULL,

    day_of_week SMALLINT NOT NULL,

    day_name TEXT NOT NULL,

    is_weekend BOOLEAN NOT NULL,

    CONSTRAINT pk_dim_date
        PRIMARY KEY (date_key),

    CONSTRAINT uq_dim_date_full_date
        UNIQUE (full_date),

    CONSTRAINT chk_dim_date_quarter
        CHECK (quarter BETWEEN 1 AND 4),

    CONSTRAINT chk_dim_date_month
        CHECK (month BETWEEN 1 AND 12),

    CONSTRAINT chk_dim_date_day
        CHECK (day BETWEEN 1 AND 31),

    CONSTRAINT chk_dim_date_day_of_week
        CHECK (day_of_week BETWEEN 1 AND 7),

    CONSTRAINT chk_dim_date_weekend
        CHECK (is_weekend = (day_of_week IN (6, 7)))

);

-- ============================================================
-- 2. CUSTOMER DIMENSION
-- ============================================================

CREATE TABLE warehouse.dim_customer (

    customer_key BIGINT
        GENERATED ALWAYS AS IDENTITY,

    customer_id TEXT NOT NULL,

    name TEXT NOT NULL,

    city TEXT NOT NULL,

    signup_date DATE NOT NULL,

    signup_year SMALLINT NOT NULL,

    signup_month SMALLINT NOT NULL,

    CONSTRAINT pk_dim_customer
        PRIMARY KEY (customer_key),

    CONSTRAINT uq_dim_customer_id
        UNIQUE (customer_id),

    CONSTRAINT chk_dim_customer_id_format
        CHECK (customer_id ~ '^C[0-9]{6}$'),

    CONSTRAINT chk_dim_customer_name
        CHECK (BTRIM(name) <> ''),

    CONSTRAINT chk_dim_customer_city
        CHECK (BTRIM(city) <> ''),

    CONSTRAINT chk_dim_customer_signup_year
        CHECK (
            signup_year = EXTRACT(YEAR FROM signup_date)
        ),

    CONSTRAINT chk_dim_customer_signup_month
        CHECK (
            signup_month = EXTRACT(MONTH FROM signup_date)
        )

);

-- ============================================================
-- 3. DRIVER DIMENSION
-- ============================================================

CREATE TABLE warehouse.dim_driver (

    driver_key BIGINT
        GENERATED ALWAYS AS IDENTITY,

    driver_id TEXT NOT NULL,

    name TEXT NOT NULL,

    city TEXT NOT NULL,

    vehicle_type TEXT NOT NULL,

    join_date DATE NOT NULL,

    join_year SMALLINT NOT NULL,

    join_month SMALLINT NOT NULL,

    CONSTRAINT pk_dim_driver
        PRIMARY KEY (driver_key),

    CONSTRAINT uq_dim_driver_id
        UNIQUE (driver_id),

    CONSTRAINT chk_dim_driver_id_format
        CHECK (driver_id ~ '^D[0-9]{5}$'),

    CONSTRAINT chk_dim_driver_name
        CHECK (BTRIM(name) <> ''),

    CONSTRAINT chk_dim_driver_city
        CHECK (BTRIM(city) <> ''),

    CONSTRAINT chk_dim_driver_vehicle_type
        CHECK (
            vehicle_type IN (
                'SUV',
                'Sedan',
                'Bike',
                'Auto',
                'Hatchback',
                'Unknown'
            )
        ),

    CONSTRAINT chk_dim_driver_join_year
        CHECK (
            join_year = EXTRACT(YEAR FROM join_date)
        ),

    CONSTRAINT chk_dim_driver_join_month
        CHECK (
            join_month = EXTRACT(MONTH FROM join_date)
        )

);

-- ============================================================
-- 4. RIDE STATUS DIMENSION
-- ============================================================

CREATE TABLE warehouse.dim_ride_status (

    ride_status_key SMALLINT
        GENERATED ALWAYS AS IDENTITY,

    ride_status TEXT NOT NULL,

    CONSTRAINT pk_dim_ride_status
        PRIMARY KEY (ride_status_key),

    CONSTRAINT uq_dim_ride_status
        UNIQUE (ride_status),

    CONSTRAINT chk_dim_ride_status
        CHECK (
            ride_status IN (
                'Completed',
                'Cancelled'
            )
        )

);


-- ============================================================
-- 5. PAYMENT DETAILS DIMENSION
-- ============================================================

CREATE TABLE warehouse.dim_payment_details (

    payment_details_key SMALLINT
        GENERATED ALWAYS AS IDENTITY,

    payment_method TEXT NOT NULL,

    payment_status TEXT NOT NULL,

    CONSTRAINT pk_dim_payment_details
        PRIMARY KEY (payment_details_key),

    CONSTRAINT uq_dim_payment_details
        UNIQUE (payment_method, payment_status),

    CONSTRAINT chk_dim_payment_method
        CHECK (
            payment_method IN (
                'UPI',
                'Card',
                'Cash',
                'Wallet'
            )
        ),

    CONSTRAINT chk_dim_payment_status
        CHECK (
            payment_status IN (
                'Success',
                'Failed'
            )
        )

);

COMMIT;