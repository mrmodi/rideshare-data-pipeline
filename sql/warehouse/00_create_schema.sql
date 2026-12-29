-- Create the warehouse schema (idempotent — safe to re-run)
BEGIN;
CREATE SCHEMA IF NOT EXISTS warehouse;
COMMIT;   