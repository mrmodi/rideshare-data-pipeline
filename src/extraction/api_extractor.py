"""Extract payment records from the REST API using pagination and retries."""

import json
import time
from pathlib import Path
from tempfile import NamedTemporaryFile

import requests

from src.config.settings import (
    PAYMENTS_API_URL,
    API_PAGE_SIZE,
    API_TIMEOUT,
    RAW_DATA_DIR,
    DEFAULT_ENCODING
)

from src.utils.logger import get_logger
from src.utils.retry import execute_with_retry


logger = get_logger(__name__)

def fetch_payment_page(session, page, page_size=API_PAGE_SIZE):

    """Retrieve one page of payment records from the REST API."""

    if page < 1:
        raise ValueError("Page number must be at least 1")

    if page_size < 1 or page_size > 1000:
        raise ValueError("Page size must be between 1 and 1000")

    response = session.get(
        PAYMENTS_API_URL,
        params={
            "page": page,
            "limit": page_size
        },
        timeout=API_TIMEOUT
    )

    response.raise_for_status()

    return response.json()


def validate_payment_response(
    response,
    requested_page,
    page_size=API_PAGE_SIZE,
    expected_total=None
):

    """Validate the structure and pagination of an API response."""

    # 1. Validate response type
    if not isinstance(response, dict):
        raise ValueError("API response must be a dictionary")

    # 2. Validate required keys
    required_keys = {"page", "limit", "total", "data"}

    missing_keys = required_keys - response.keys()

    if missing_keys:
        raise ValueError(
            f"Missing API response keys: {sorted(missing_keys)}"
        )

    # 3. Validate page number
    if (
        type(response["page"]) is not int
        or response["page"] != requested_page
    ):
        raise ValueError("Unexpected API page number")

    # 4. Validate page limit
    if (
        type(response["limit"]) is not int
        or response["limit"] != page_size
    ):
        raise ValueError("Unexpected API page limit")

    # 5. Validate total record count
    total = response["total"]

    if type(total) is not int or total < 0:
        raise ValueError("Invalid total record count")

    # 6. Validate total consistency
    if expected_total is not None and total != expected_total:
        raise ValueError(
            "API total record count changed during extraction"
        )

    # 7. Validate data structure
    records = response["data"]

    if not isinstance(records, list):
        raise ValueError("API data must be a list")

    # 8. Validate individual record types
    if not all(isinstance(record, dict) for record in records):
        raise ValueError("API contains invalid record types")

    # 9. Calculate expected records for this page
    offset = (requested_page - 1) * page_size

    expected_records = min(page_size,max(0, total - offset))

    # 10. Validate received record count
    if len(records) != expected_records:
        raise ValueError(
            f"Expected {expected_records} records "
            f"but received {len(records)}"
        )

    return True

def get_payment_page(
    session,
    page,
    page_size=API_PAGE_SIZE,
    expected_total=None
):

    """Retrieve and validate a payment page with automatic retries."""

    def operation():

        return fetch_payment_page(
            session=session,
            page=page,
            page_size=page_size
        )

    response = execute_with_retry(operation,operation_name=f"Payment API page {page}")

    validate_payment_response(
        response=response,
        requested_page=page,
        page_size=page_size,
        expected_total=expected_total
    )

    return response

def extract_payments():

    """Extract all payment records using pagination and retries."""

    start_time = time.perf_counter()

    output_file = RAW_DATA_DIR / "payments.json"

    temp_file = None

    total_records = 0
    total_pages = 0
    expected_total = None
    page = 1

    logger.info("Payment API extraction started")

    try:

        # Create raw directory if required
        RAW_DATA_DIR.mkdir(parents=True, exist_ok=True)

        # Create a reusable HTTP session
        with requests.Session() as session:

            # Create temporary output file
            with NamedTemporaryFile(
                mode="w",
                encoding=DEFAULT_ENCODING,
                dir=RAW_DATA_DIR,
                prefix="payments_",
                suffix=".tmp",
                delete=False
            ) as file:

                temp_file = Path(file.name)

                # Start JSON array
                file.write("[\n")

                while True:

                    # Retrieve and validate one page
                    response = get_payment_page(
                        session=session,
                        page=page,
                        page_size=API_PAGE_SIZE,
                        expected_total=expected_total
                    )

                    # Capture total records from first response
                    if expected_total is None:

                        expected_total = response["total"]

                        logger.info(
                            "Total available payment records: %s",
                            expected_total
                        )

                        if expected_total == 0:
                            raise ValueError(
                                "Payment API contains no records"
                            )

                    records = response["data"]

                    # Write individual payment records
                    for record in records:

                        if total_records > 0:
                            file.write(",\n")

                        json.dump(
                            record,
                            file,
                            ensure_ascii=False,
                            allow_nan=False
                        )

                        total_records += 1

                    total_pages += 1

                    logger.info(
                        "Payment page %s written | "
                        "Records: %s | Cumulative: %s",
                        page,
                        len(records),
                        total_records
                    )

                    # Stop after retrieving all records
                    if total_records >= expected_total:
                        break

                    # Move to next page
                    page += 1

                # Close JSON array
                file.write("\n]")

        # Verify final record count
        if total_records != expected_total:
            raise ValueError(
                f"Expected {expected_total} records "
                f"but extracted {total_records}"
            )

        # Publish successful extraction
        temp_file.replace(output_file)

        execution_time = round(
            time.perf_counter() - start_time,
            4
        )

        logger.info(
            "Payment extraction completed | "
            "Records: %s | Pages: %s | Duration: %.4f seconds",
            total_records,
            total_pages,
            execution_time
        )

        return {
            "source": "payments",
            "status": "Success",
            "records_extracted": total_records,
            "pages_processed": total_pages,
            "output_file": str(output_file),
            "execution_time_seconds": execution_time
        }

    except (
        requests.exceptions.RequestException,
        OSError,
        ValueError,
        TypeError
    ):

        logger.exception("Payment API extraction failed")

        raise

    finally:

        # Remove incomplete temporary file
        if temp_file is not None:
            temp_file.unlink(missing_ok=True)


def main():

    """Execute payment extraction and display the final summary."""

    result = extract_payments()

    print("=" * 70)
    print("PAYMENT API EXTRACTION")
    print("=" * 70)

    print(f"Source: {result['source']}")
    print(f"Status: {result['status']}")
    print(f"Records extracted: {result['records_extracted']:,}")
    print(f"Pages processed: {result['pages_processed']:,}")
    print(f"Output file: {result['output_file']}")
    print(f"Execution time: {result['execution_time_seconds']:.4f} seconds")

    print("=" * 70)


if __name__ == "__main__":
    main()