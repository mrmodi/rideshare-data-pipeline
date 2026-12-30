"""Central configuration for the ride-sharing data pipeline."""
import os
from pathlib import Path

# Project configuration

PROJECT_NAME = "Ride-Sharing Data Pipeline"
PROJECT_VERSION = "0.1.0"

DEFAULT_ENCODING = "utf-8"
DEFAULT_CURRENCY = "INR"

# Project root directory

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Data directories

DATA_DIR = PROJECT_ROOT / "data"
SOURCE_DATA_DIR = DATA_DIR / "source"
RAW_DATA_DIR = DATA_DIR / "raw"
PARQUET_DATA_DIR = DATA_DIR / "parquet"

# Extracted raw dataset paths

RAW_CUSTOMERS_FILE = RAW_DATA_DIR / "customers.csv"
RAW_DRIVERS_FILE = RAW_DATA_DIR / "drivers.json"
RAW_RIDES_FILE = RAW_DATA_DIR / "rides.json"
RAW_PAYMENTS_FILE = RAW_DATA_DIR / "payments.json"


# Project directories

LOGS_DIR = PROJECT_ROOT / "logs"
TESTS_DIR = PROJECT_ROOT / "tests"
DOCS_DIR = PROJECT_ROOT / "docs"

# Source dataset paths

CUSTOMERS_FILE = SOURCE_DATA_DIR / "customers.csv"
DRIVERS_FILE = SOURCE_DATA_DIR / "drivers.json"
RIDES_FILE = SOURCE_DATA_DIR / "rides.json"

# Extraction configuration

CSV_CHUNK_SIZE = 10_000
JSON_BATCH_SIZE = 10_000

# Payment API configuration

PAYMENTS_API_URL = os.getenv("PAYMENTS_API_URL", "http://localhost:8000/payments")

API_PAGE_SIZE = 1_000   #Maximum records requested per page
API_TIMEOUT = 30        #Connection and read timeout in seconds when passed to requests

# Retry configuration

MAX_RETRIES = 3                 #Maximum additional retry attempts
INITIAL_RETRY_DELAY = 1         #Waiting time before the first retry
BACKOFF_MULTIPLIER = 2          #Multiplies the previous waiting time
MAX_RETRY_DELAY = 30            #Maximum calculated waiting time for an individual retry

# Logging configuration

LOG_LEVEL = "INFO"

LOG_FILE = LOGS_DIR / "pipeline.log"

LOG_FORMAT = ("%(asctime)s - %(name)s - %(levelname)s - %(message)s")

# Database configuration

ENV_FILE = PROJECT_ROOT / ".env"

DB_CONNECT_TIMEOUT = 10

EXPECTED_DATABASE = "rideshare_analytics_db"

WAREHOUSE_SCHEMA = "warehouse"

# Warehouse loading configuration

DATE_DIMENSION_START = "2024-01-01"

DATE_DIMENSION_END = "2026-12-31"

DB_BATCH_SIZE = 10_000