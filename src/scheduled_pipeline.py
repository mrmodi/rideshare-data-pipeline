"""Prepare and execute the scheduled ride-sharing ETL pipeline."""

import argparse
import logging
import os
import subprocess
import sys
import time

from datetime import datetime
from uuid import uuid4

import requests

from src.config.settings import (
    PROJECT_ROOT,
    SOURCE_DATA_DIR,
    LOGS_DIR,
    PAYMENTS_API_URL
)

from src.database.connection import check_database_connection


# ============================================================
# SCHEDULER CONFIGURATION
# ============================================================

API_SCRIPT = SOURCE_DATA_DIR / "payments_api.py"

API_STARTUP_TIMEOUT = 60

API_CHECK_INTERVAL = 2

API_REQUEST_TIMEOUT = 5

API_TEST_PARAMS = {
    "page": 1,
    "limit": 1
}

PIPELINE_MODULE = "src.pipeline_runner"


# ============================================================
# FUNCTION 1 - CONFIGURE SCHEDULER LOGGING
# ============================================================

def configure_scheduler_logger():

    """Create a separate log file for scheduler execution."""

    LOGS_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    run_id = (
        datetime.now().strftime("%Y%m%d_%H%M%S")
        + "_"
        + uuid4().hex
    )

    log_path = LOGS_DIR / f"scheduler_{run_id}.log"

    logger = logging.getLogger("scheduled_pipeline")

    logger.setLevel(logging.INFO)

    logger.propagate = False

    # Close any previously attached handlers

    for handler in logger.handlers[:]:

        logger.removeHandler(handler)

        handler.close()

    formatter = logging.Formatter(
        "%(asctime)s - %(levelname)s - %(message)s"
    )

    # File logging

    file_handler = logging.FileHandler(
        log_path,
        mode="x",
        encoding="utf-8"
    )

    file_handler.setFormatter(formatter)

    # Terminal logging

    console_handler = logging.StreamHandler(sys.stdout)

    console_handler.setFormatter(formatter)

    # Register both handlers

    logger.addHandler(file_handler)

    logger.addHandler(console_handler)

    logger.info("Scheduler run ID: %s", run_id)

    logger.info("Scheduler log: %s", log_path)

    return logger


# ============================================================
# FUNCTION 2 - CHECK PAYMENT API AVAILABILITY
# ============================================================

def check_payment_api():

    """Verify payment API connectivity and response structure."""

    try:

        response = requests.get(
            PAYMENTS_API_URL,
            params=API_TEST_PARAMS,
            timeout=API_REQUEST_TIMEOUT
        )

        response.raise_for_status()

        result = response.json()

        if not isinstance(result, dict):

            return False

        records = result.get("data")

        return (

            result.get("page") == 1

            and result.get("limit") == 1

            and type(result.get("total")) is int

            and result["total"] > 0

            and isinstance(records, list)

            and len(records) == 1

            and isinstance(records[0], dict)

            and "payment_id" in records[0]

            and "ride_id" in records[0]
        )

    except (requests.RequestException, ValueError):

        return False


# ============================================================
# FUNCTION 3 - START PAYMENT API
# ============================================================

def start_payment_api(logger):

    """Start the local payment API as a child process."""

    if not API_SCRIPT.is_file():

        raise FileNotFoundError(
            f"Payment API script not found: {API_SCRIPT}"
        )

    if not (SOURCE_DATA_DIR / "payments.json").is_file():

        raise FileNotFoundError(
            "Payment source file not found"
        )

    logger.info("Starting payment API")

    api_log_path = LOGS_DIR / "payment_api.log"

    command = [
        sys.executable,
        "-u",
        str(API_SCRIPT)
    ]

    with api_log_path.open(
        "a",
        encoding="utf-8"
    ) as api_log:

        process = subprocess.Popen(

            command,

            cwd=PROJECT_ROOT,

            env={
                **os.environ,
                "PYTHONIOENCODING": "utf-8"
            },

            stdout=api_log,

            stderr=subprocess.STDOUT
        )

    logger.info(
        "Payment API process started | PID: %s",
        process.pid
    )

    return process


# ============================================================
# FUNCTION 4 - WAIT FOR PAYMENT API
# ============================================================

def wait_for_payment_api(process, logger):

    """Wait until the newly started payment API is ready."""

    deadline = time.monotonic() + API_STARTUP_TIMEOUT

    while time.monotonic() < deadline:

        # Check whether the server exited unexpectedly

        if process.poll() is not None:

            raise RuntimeError(
                "Payment API stopped during startup. "
                "Check logs/payment_api.log"
            )

        # Check API availability

        if check_payment_api():

            if process.poll() is not None:

                raise RuntimeError(
                    "Payment API process exited unexpectedly"
                )

            logger.info("Payment API is ready")

            return

        logger.info(
            "Waiting for payment API. Retrying in %s seconds",
            API_CHECK_INTERVAL
        )

        time.sleep(API_CHECK_INTERVAL)

    raise TimeoutError(
        "Payment API did not become available "
        f"within approximately {API_STARTUP_TIMEOUT} seconds"
    )


# ============================================================
# FUNCTION 5 - STOP PAYMENT API
# ============================================================

def stop_payment_api(process, logger):

    """Stop only the payment API started by this script."""

    if process is None:

        return

    if process.poll() is not None:

        logger.info("Payment API process already stopped")

        return

    logger.info("Stopping payment API")

    process.terminate()

    try:

        process.wait(timeout=10)

    except subprocess.TimeoutExpired:

        logger.warning(
            "Payment API did not stop within 10 seconds"
        )

        process.kill()

        process.wait()

    logger.info("Payment API stopped successfully")


# ============================================================
# FUNCTION 6 - EXECUTE THE PIPELINE RUNNER
# ============================================================

def execute_pipeline_runner(logger):

    """Execute the existing centralized ETL pipeline."""

    command = [
        sys.executable,
        "-u",
        "-m",
        PIPELINE_MODULE,
        "--run"
    ]

    logger.info("Starting centralized ETL pipeline")

    started = time.perf_counter()

    result = subprocess.run(

        command,

        cwd=PROJECT_ROOT,

        env={
            **os.environ,
            "PYTHONIOENCODING": "utf-8"
        },

        check=False
    )

    duration = time.perf_counter() - started

    logger.info(
        "Pipeline execution finished | "
        "Exit code: %s | Duration: %.2f seconds",
        result.returncode,
        duration
    )

    return result.returncode


# ============================================================
# FUNCTION 7 - MANAGE SCHEDULED EXECUTION
# ============================================================

def run_scheduled_pipeline(check_only=False):

    """Check dependencies and execute the scheduled pipeline."""

    logger = configure_scheduler_logger()

    started = time.perf_counter()

    api_process = None

    exit_code = 1

    try:

        logger.info("Scheduled execution started")

        logger.info(
            "Python interpreter: %s",
            sys.executable
        )

        logger.info(
            "Project directory: %s",
            PROJECT_ROOT
        )

        # ====================================================
        # VERIFY POSTGRESQL
        # ====================================================

        logger.info("Checking PostgreSQL connection")

        if not check_database_connection():

            raise ConnectionError(
                "PostgreSQL connection verification failed"
            )

        logger.info(
            "PostgreSQL connection verified successfully"
        )

        # ====================================================
        # VERIFY PAYMENT API
        # ====================================================

        logger.info("Checking payment API availability")

        if check_payment_api():

            logger.info(
                "Payment API is already running"
            )

        else:

            logger.info(
                "Payment API is unavailable"
            )

            api_process = start_payment_api(logger)

            wait_for_payment_api(
                api_process,
                logger
            )

        # ====================================================
        # CHECK MODE OR ACTUAL EXECUTION
        # ====================================================

        if check_only:

            logger.info(
                "Dependency verification completed successfully"
            )

            logger.info("No ETL operations executed")

            exit_code = 0

        else:

            exit_code = execute_pipeline_runner(logger)

            if exit_code != 0:

                logger.error(
                    "Centralized pipeline failed with exit code %s",
                    exit_code
                )

            else:

                logger.info(
                    "Centralized pipeline completed successfully"
                )

    except KeyboardInterrupt:

        logger.warning(
            "Scheduled execution interrupted manually"
        )

        exit_code = 130

    except Exception:

        logger.exception(
            "Scheduled execution failed"
        )

        exit_code = 1

    finally:

        # Stop only the API started by this script

        if api_process is not None:

            try:

                stop_payment_api(
                    api_process,
                    logger
                )

            except Exception:

                logger.exception(
                    "Payment API cleanup failed"
                )

                exit_code = 1

        duration = time.perf_counter() - started

        if exit_code == 0:

            status = "PASSED"

        elif exit_code == 130:

            status = "INTERRUPTED"

        else:

            status = "FAILED"

        logger.info(
            "FINAL SCHEDULER SUMMARY | "
            "Status: %s | "
            "Exit code: %s | "
            "Duration: %.2f seconds",
            status,
            exit_code,
            duration
        )

    return exit_code


# ============================================================
# FUNCTION 8 - COMMAND-LINE ARGUMENTS
# ============================================================

def main():

    parser = argparse.ArgumentParser(
        description="Scheduled ride-sharing ETL execution"
    )

    mode = parser.add_mutually_exclusive_group(
        required=True
    )

    mode.add_argument(
        "--check",
        action="store_true",
        help="Verify PostgreSQL and payment API dependencies"
    )

    mode.add_argument(
        "--run",
        action="store_true",
        help="Execute the complete scheduled ETL pipeline"
    )

    args = parser.parse_args()

    return run_scheduled_pipeline(
        check_only=args.check
    )


# ============================================================
# PROGRAM ENTRY POINT
# ============================================================

if __name__ == "__main__":

    sys.exit(main())