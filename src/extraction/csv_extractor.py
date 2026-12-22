"""CSV extraction utilities for the ride-sharing data pipeline."""

import csv

from itertools import islice

from src.config.settings import (
    CUSTOMERS_FILE,
    RAW_DATA_DIR,
    CSV_CHUNK_SIZE,
    DEFAULT_ENCODING,
)

from src.utils.logger import get_logger

import time

from tempfile import NamedTemporaryFile
from pathlib import Path


logger = get_logger(__name__)

def read_csv_chunks(file_path, chunk_size=CSV_CHUNK_SIZE):
    """Read CSV records in manageable chunks."""

    if chunk_size <= 0:
        raise ValueError("Chunk size must be greater than zero")

    with open(file_path,mode="r",encoding=DEFAULT_ENCODING,newline="") as file:

        reader = csv.DictReader(file)

        while True:

            chunk = list(islice(reader, chunk_size))

            if not chunk:
                break

            yield chunk

def extract_customers():
    """Extract customer records into raw CSV storage."""

    start_time = time.perf_counter()

    total_records = 0
    total_chunks = 0

    output_file = RAW_DATA_DIR / "customers.csv"

    temp_file = None

    logger.info("Customer CSV extraction started")

    try:

        RAW_DATA_DIR.mkdir(parents=True,exist_ok=True)

        with NamedTemporaryFile(
            mode="w",
            encoding=DEFAULT_ENCODING,
            newline="",
            dir=RAW_DATA_DIR,
            prefix="customers_",
            suffix=".tmp",
            delete=False
        ) as file:

            # saves the temporary file's location in a form that allows us to rename or delete it later
            temp_file = Path(file.name)

            writer = None

            for chunk in read_csv_chunks(CUSTOMERS_FILE):

                total_chunks += 1

                if writer is None:

                    writer = csv.DictWriter(file,fieldnames=chunk[0].keys())
                    writer.writeheader()

                writer.writerows(chunk)

                total_records += len(chunk)

                logger.info(
                    "Customer chunk %s written | "
                    "Records: %s | Cumulative: %s",
                    total_chunks,
                    len(chunk),
                    total_records
                )

        if total_records == 0:
            raise ValueError("Customer source file contains no records")

        temp_file.replace(output_file)

        execution_time = time.perf_counter() - start_time

        logger.info(
            "Customer extraction completed | "
            "Records: %s | Chunks: %s | Duration: %.4f seconds",
            total_records,
            total_chunks,
            execution_time
        )

        return {
            "source": "customers",
            "status": "Success",
            "records_extracted": total_records,
            "chunks_processed": total_chunks,
            "output_file": str(output_file),
            "execution_time_seconds": round(execution_time, 4)
        }

    except (OSError, csv.Error, ValueError):

        logger.exception("Customer CSV extraction failed")

        raise

    finally:

        if temp_file is not None:
            temp_file.unlink(missing_ok=True)

def main():

    result = extract_customers()

    print("=" * 65)
    print("CUSTOMER CSV EXTRACTION")
    print("=" * 65)

    print("Source:", result["source"])
    print("Status:", result["status"])
    print(f"Records extracted: {result['records_extracted']:,}")
    print("Chunks processed:", result["chunks_processed"])
    print("Output file:", result["output_file"])
    print("Execution time:", result["execution_time_seconds"])

    print("=" * 65)


if __name__ == "__main__":
    main()