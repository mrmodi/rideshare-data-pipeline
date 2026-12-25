BEGIN;

-- ============================================================
-- 1. RIDE FACT TABLE
-- ============================================================

CREATE TABLE warehouse.fact_rides (

    ride_id TEXT NOT NULL,

    date_key INTEGER NOT NULL,

    customer_key BIGINT NOT NULL,

    driver_key BIGINT NOT NULL,

    ride_status_key SMALLINT NOT NULL,

    requested_at TIMESTAMP NOT NULL,

    cancelled_by TEXT,

    fare_amount NUMERIC(12, 2),

    ride_distance_km NUMERIC(10, 2),

    ride_duration_min NUMERIC(10, 2),

    rating NUMERIC(3, 2),

    ride_count SMALLINT NOT NULL DEFAULT 1,

    -- Primary key

    CONSTRAINT pk_fact_rides
        PRIMARY KEY (ride_id),

    -- Foreign keys

    CONSTRAINT fk_fact_rides_date
        FOREIGN KEY (date_key)
        REFERENCES warehouse.dim_date (date_key)
        ON DELETE RESTRICT,

    CONSTRAINT fk_fact_rides_customer
        FOREIGN KEY (customer_key)
        REFERENCES warehouse.dim_customer (customer_key)
        ON DELETE RESTRICT,

    CONSTRAINT fk_fact_rides_driver
        FOREIGN KEY (driver_key)
        REFERENCES warehouse.dim_driver (driver_key)
        ON DELETE RESTRICT,

    CONSTRAINT fk_fact_rides_status
        FOREIGN KEY (ride_status_key)
        REFERENCES warehouse.dim_ride_status (ride_status_key)
        ON DELETE RESTRICT,

    -- Business rules

    CONSTRAINT chk_fact_rides_id
        CHECK (ride_id ~ '^R[0-9]{7}$'),

    CONSTRAINT chk_fact_rides_fare
        CHECK (fare_amount >= 0),

    CONSTRAINT chk_fact_rides_distance
        CHECK (ride_distance_km >= 0),

    CONSTRAINT chk_fact_rides_duration
        CHECK (ride_duration_min > 0),

    CONSTRAINT chk_fact_rides_rating
        CHECK (rating BETWEEN 1 AND 5),

    CONSTRAINT chk_fact_rides_count
        CHECK (ride_count = 1)

);

-- ============================================================
-- 2. PAYMENT FACT TABLE
-- ============================================================

CREATE TABLE warehouse.fact_payments (

    payment_id TEXT NOT NULL,

    ride_id TEXT NOT NULL,

    date_key INTEGER NOT NULL,

    customer_key BIGINT NOT NULL,

    payment_details_key SMALLINT NOT NULL,

    paid_at TIMESTAMP NOT NULL,

    payment_amount NUMERIC(12, 2) NOT NULL,

    payment_attempt_count SMALLINT NOT NULL DEFAULT 1,

    successful_payment_count SMALLINT NOT NULL,

    failed_payment_count SMALLINT NOT NULL,

    successful_payment_amount NUMERIC(12, 2) NOT NULL,

    failed_payment_amount NUMERIC(12, 2) NOT NULL,

    -- Primary key

    CONSTRAINT pk_fact_payments
        PRIMARY KEY (payment_id),

    -- Foreign keys

    CONSTRAINT fk_fact_payments_date
        FOREIGN KEY (date_key)
        REFERENCES warehouse.dim_date (date_key)
        ON DELETE RESTRICT,

    CONSTRAINT fk_fact_payments_customer
        FOREIGN KEY (customer_key)
        REFERENCES warehouse.dim_customer (customer_key)
        ON DELETE RESTRICT,

    CONSTRAINT fk_fact_payments_details
        FOREIGN KEY (payment_details_key)
        REFERENCES warehouse.dim_payment_details
            (payment_details_key)
        ON DELETE RESTRICT,

    -- Identifier validation

    CONSTRAINT chk_fact_payments_id
        CHECK (payment_id ~ '^P[0-9]{7}$'),

    CONSTRAINT chk_fact_payments_ride_id
        CHECK (ride_id ~ '^R[0-9]{7}$'),

    -- Payment amount validation

    CONSTRAINT chk_fact_payments_amount
        CHECK (
            payment_amount > 0
            AND payment_amount <> 'NaN'::NUMERIC
        ),

    -- Payment count validation

    CONSTRAINT chk_fact_payments_attempt_count
        CHECK (payment_attempt_count = 1),

    CONSTRAINT chk_fact_payments_success_count
        CHECK (successful_payment_count IN (0, 1)),

    CONSTRAINT chk_fact_payments_failed_count
        CHECK (failed_payment_count IN (0, 1)),

    CONSTRAINT chk_fact_payments_count_accounting
        CHECK (
            successful_payment_count
            + failed_payment_count
            = payment_attempt_count
        ),

    -- Financial validation

    CONSTRAINT chk_fact_payments_success_amount
        CHECK (
            successful_payment_amount
            = payment_amount * successful_payment_count
        ),

    CONSTRAINT chk_fact_payments_failed_amount
        CHECK (
            failed_payment_amount
            = payment_amount * failed_payment_count
        ),

    CONSTRAINT chk_fact_payments_amount_accounting
        CHECK (
            successful_payment_amount
            + failed_payment_amount
            = payment_amount
        )

);

COMMIT;